"""Start again: delete from BioT what this project created, and nothing else (OB-07).

`look` reads BioT and gives the list. It holds only objects of the deployment record, each compared
with what BioT has now, and what hangs on the project's own test data: the alerts of its test device
and patient, and results that its own plugin made from its test records. When anything else hangs on
them, `look` says what, and nothing is deleted. That also protects an environment in real use.
The record can come from a file that somebody else made. So test data must also look like test data,
and an organization goes only when this computer knows that the project created it.

`delete` goes through the list, one after the other. It looks once more before a device, a patient,
a template and an organization, reads each one back as gone, and takes it out of the record at once.
A refusal stops the run, and the next run goes on with what is left. It never sends `force`, and
never changes the Patient template.
"""

import re
import shutil
from collections import namedtuple
from functools import partial

from biot_onboard import access, blueprint, extend, handover, saving
from biot_onboard import model as m
from biot_onboard.env import ApiError, records_paths
from biot_onboard.plugin_deploy import LIVE_PREFIX, fingerprint
from biot_onboard.plugin_deploy import PATH as PLUGINS
from biot_onboard.record import find, our_templates, put, remove
from biot_virtual_device.device import iso, parse
from biot_virtual_device.mqtt import certificate_folder

TEMPLATES = "/settings/v1/templates"
DEVICES, OF_DEVICES = "/device/v2/devices", "/device/v1/devices"
ORGANIZATIONS = "/organization/v1/organizations"
USERS = "/organization/v1/users/organizations"
CAREGIVERS = "/organization/v1/users/caregivers"
PATIENTS = "/organization/v1/users/patients"
RECORDS = "/generic-entity/v1/generic-entities"
USED_IN = {
    "device": DEVICES,
    "usage-session": f"{OF_DEVICES}/usage-sessions",
    "command": f"{OF_DEVICES}/commands",
    "device-alert": f"{OF_DEVICES}/alerts",
    "patient-alert": f"{PATIENTS}/alerts",
    "organization-user": USERS,
    "caregiver": CAREGIVERS,
    "generic-entity": RECORDS,
}
WORDS = {
    "device": "device",
    "usage-session": "session",
    "command": "command",
    "device-alert": "alert",
    "patient-alert": "alert",
    "organization-user": "user",
    "caregiver": "caregiver",
    "generic-entity": "record",
}
# How the virtual device calls its device and its patients, also in earlier versions.
TEST_DEVICE = re.compile(r"[a-z0-9_]+_virtual_\d{3}")
TEST_PATIENT = re.compile(r"(Virtual|Quiet)( [a-z0-9_]+)? Testpatient\d*")
PAGE = 100
MOST = 1000  # more objects than a test makes, so the rest needs no reading

# One deletion: with which connection, the call, its name for the user, its entry in the record, for
# a template the search (path, filters) that finds what is stored with it, and what to ask again
# directly before it: a function that gives the reasons not to do it.
Step = namedtuple("Step", "connection path label entry stored check", defaults=(None,) * 3)
Found = namedtuple("Found", "steps stays reasons users checks", defaults=((), ()))


class StartAgainError(ValueError):
    """Something is not as expected. Nothing more is deleted."""


def points_to(template):
    """The ids of the templates that this one needs."""
    parent = template.get("parentTemplate") or {}
    found = {template.get("parentTemplateId"), parent.get("id")}
    for group in ("builtInAttributes", "customAttributes"):
        for attribute in template[group]:
            reference = attribute.get("referenceConfiguration") or {}
            found |= set(reference.get("validTemplatesToReference") or [])
    return found - {None, template["id"]}


def users_first(templates):
    """The templates in an order that deletes the users of a template before it."""
    order, left = [], dict(templates)
    while left:
        free = [i for i in left if not any(i in points_to(t) for k, t in left.items() if k != i)]
        if not free:
            names = ", ".join(sorted(t["name"] for t in left.values()))
            raise StartAgainError(f"these templates point to each other: {names}")
        order += [left.pop(i) for i in free]
    return order


def limits(env, record, templates):
    """[(kind, id)] of the project's access rules, then of their conditions, as far as they exist.

    A condition that another rule uses stays: without it, that rule might refuse everybody.
    """
    noted = [o["name"] for o in record["objects"] if o["kind"] == "access-condition"]
    if not noted:
        return []
    live = _items([env], f"{access.CONTROL}/rules", {}, "id").values()
    found = []
    for name in noted:
        template = name.removesuffix("_role")
        body, rule = access.bodies(template, ""), access.rule_id(template)
        ours, condition = env.access_object("rules", rule), env.access_object("conditions", name)
        if (ours or condition) and template not in templates:
            raise StartAgainError(f"{name} does not belong to these templates")
        for other in live:
            if name in {id_ for id_, _ in access.conditions(other)} and other["id"] != rule:
                raise StartAgainError(
                    f"the access rule {other['id']} is not ours and uses the condition {name}"
                )
        if ours:
            if not find(record, "access-rule", rule) or not access.same_aim(body["rule"], ours):
                raise StartAgainError(
                    f"the access rule {rule} is not what this project made. If you do not need "
                    f"your change, delete the rule in the Console"
                )
            found.append(("rules", rule))
        if condition:
            if not access.same_condition(body["condition"], condition):
                raise StartAgainError(
                    f"the access condition {name} is not what this project made. If you do not "
                    f"need your change, delete it in the Console"
                )
            found.append(("conditions", name))
    return sorted(found, key=lambda item: item[0] != "rules")


def one_line(text):
    """A name from BioT can hold a line break, and the list has one line for each object."""
    return " ".join(str(text).split())


def _shown(step):
    claimed = step.entry and step.entry.get("claimed")
    return one_line(step.label) + (" (named by the loaded file)" if claimed else "")


def code(steps):
    """Changes when the list does, also when its length stays the same."""
    return m.digest(sorted([step.path, step.label] for step in steps))[:8]


def _items(connections, path, filters, id_name="_id"):
    """{id: item} of a search, as all of these logins see it.

    The first one sees the most: the manufacturer's sees every organization. When it is refused,
    the answer of the other login would hide what is missing.
    """
    found, refusal, answered = {}, None, False
    for connection in connections:
        page, total = 0, 1
        while page * PAGE < total:
            request = {"filter": filters} if filters else {}
            try:
                answer = connection.search(path, **request, limit=PAGE, page=page)
            except ApiError as error:
                if error.status not in (403, 404):
                    raise  # no answer is not an empty answer
                if error.status == 403 and connection is connections[0]:
                    raise StartAgainError(
                        f"BioT does not let this login search {path}, so nobody can tell what "
                        f"else is there"
                    ) from error
                refusal = error
                break
            answered = True
            found |= {item[id_name]: item for item in answer["data"]}
            total, page = answer["metadata"]["page"]["totalResults"], page + 1
            if filters and len(found) > MOST:
                break
    if refusal and not answered:
        raise refusal
    return found


def _made(item):
    """Whether this project created the organization. Earlier versions noted only the answer."""
    return not item.get("claimed") and bool(item.get("created") or item.get("httpStatus"))


def _id(item, name):
    return (item.get(name) or {}).get("id")


def _full_name(patient):
    name = patient.get("_name") or {}
    return f"{name.get('firstName', '')} {name.get('lastName', '')}".strip()


def _gone(connection, path):
    """Whether BioT says that it is not there. No clear answer raises."""
    status, answer = connection.try_get(path)
    if status not in (200, 404):
        raise ApiError("GET", path, status, answer)
    return None if status == 404 else answer


class Looker:
    """Reads, and never writes. `site` is the login of the test organization, or None."""

    def __init__(self, env, site, record, prefix=None):
        self.env, self.site, self.record, self.prefix = env, site, record, prefix
        self.connections = [env, site] if site else [env]
        self.reasons, self.stays, self._version = [], [], None
        self.users = []  # the emails of the users that go with their organization
        self.live = self.templates_now()

    def templates_now(self):
        return {template["id"]: template for template in self.env.templates()}

    def entries(self, kind):
        return [item for item in self.record["objects"] if item["kind"] == kind]

    def ids(self, kind):
        return {item["id"] for item in self.entries(kind) if item["id"]}

    def stop(self, reason):
        reason = one_line(reason)
        if reason not in self.reasons:
            self.reasons.append(reason)

    # The parts, each as steps

    def templates(self):
        ours = {}
        for item in self.entries("template"):
            same = next((t for t in self.live.values() if t["name"] == item["name"]), None)
            found = self.live.get(item["id"])
            if not item["id"] and same:
                self.unclear(f"the template {item['name']}", "“Review and apply”")
            elif found and found["name"] != item["name"]:
                self.stop(f"the template {item['name']} is now called {found['name']}")
            elif found and item.get("claimed") and not self.has_prefix(item["name"]):
                self.stop(
                    f"the loaded file says that this project created the template {item['name']}, "
                    f"but the name does not begin with the prefix of your data model"
                )
            elif found:
                ours[item["id"]] = found
            elif same:
                self.stop(f"the template {item['name']} is not the one that this project created")
        for template in self.live.values():
            used = points_to(template) & ours.keys()
            if template["id"] not in ours and used:
                names = ", ".join(sorted(ours[i]["name"] for i in used))
                self.stop(
                    f"the template {template['name']} is not in this project and points to {names}"
                )
        return users_first(ours)

    def has_prefix(self, name):
        return bool(self.prefix) and name.startswith(f"{self.prefix}_")

    def unclear(self, what, step):
        self.stop(
            f"BioT gave no clear answer when {what} was created, and it exists. Go to {step} "
            f"and run it once more, so that the project knows whether it is its own"
        )

    def plugins(self):
        steps = []
        for item in self.entries("plugin"):
            path = f"{PLUGINS}/{item['id']}"
            live = _gone(self.env, path)
            if not live:
                continue
            about = item["plugin"]
            if item.get("claimed"):
                self.stop(
                    f"only the loaded file says that this project deployed the plugin "
                    f"{item['name']}, and its code would be lost. If it is yours, delete it in "
                    f"the Console"
                )
            elif item["id"] != LIVE_PREFIX + item["name"]:
                self.stop(f"the plugin {item['id']} is not the one that this project deployed")
            elif fingerprint(live) not in (about["live"], about.get("sent")):
                self.stop(
                    f"the plugin {item['id']} was changed in the Console. If you do not need that "
                    f"change, delete the plugin there"
                )
            label = f"plugin {live.get('displayName') or item['name']}"
            steps.append(Step(self.env, path, label, item))
        return steps

    def organizations(self):
        """[(entry, live)] of the organizations that this project created."""
        found = []
        for item in self.entries("organization"):
            if not item["id"]:
                if _items([self.env], ORGANIZATIONS, {"_name": {"eq": item["name"]}}):
                    self.unclear(f"the organization {item['name']}", "“First data”")
                continue
            live = _gone(self.env, f"{ORGANIZATIONS}/{item['id']}")
            if not live:
                continue
            if not _made(item):
                self.stays.append(
                    f"the organization {item['name']}: the project does not know that it created it"
                )
            elif live.get("_name") != item["name"]:
                self.stop(f"the organization {item['name']} is now called {live.get('_name')}")
            else:
                found.append((item, live))
        return found

    def entities(self, templates):
        """What is stored with the project's own templates, the users of an object before it."""
        test = {kind: self.ids(kind) for kind in ("device", "patient", "generic-entity")}
        test["device"] = {id_ for id_ in test["device"] if TEST_DEVICE.fullmatch(id_)}
        written = {id_: n for n, id_ in enumerate(o["id"] for o in self.record["objects"])}
        steps = []
        for template in templates:
            kind = template["entityTypeName"]
            path, filters = self.stored_with(template)
            items = _items(self.connections, path, filters)
            foreign = 0
            for id_, item in sorted(items.items(), key=lambda i: -written.get(i[0], len(written))):
                if kind in ("device", "generic-entity"):
                    name = id_ if kind == "device" else item.get("_name")
                    if name in self.unanswered(kind):
                        self.unclear(f"the {WORDS[kind]} {name}", "“First data”")
                        continue
                step = self.entity(kind, id_, item, path, test)
                if step:
                    steps.append(step)
                else:
                    foreign += 1
            if foreign:
                word = WORDS[kind] + ("s" if foreign > 1 else "")
                self.stop(
                    f"{foreign} {word} of {template['displayName']} ({template['name']}) "
                    f"{'are' if foreign > 1 else 'is'} not from this project's test"
                )
        return steps

    def unanswered(self, kind):
        """The names of test data that BioT never confirmed. Usually nothing of it exists."""
        return {item["name"] for item in self.entries(kind) if not item["id"]}

    def noted_session(self, item):
        """A session without an id in the record is found by its device and its start, which the
        engine notes before it sends anything."""
        start = item.get("_startTime")
        begin = f"{_id(item, '_device')} {iso(parse(start))} " if start else None
        found = (o for o in self.entries("usage-session") if not o["id"])
        return next((o for o in found if begin and f"{o['name']} ".startswith(begin)), None)

    def entity(self, kind, id_, item, path, test):
        """The step that deletes it, or None when it is not ours."""
        entry = next((o for o in self.entries(kind) if o["id"] == id_), None)
        if kind == "usage-session" and not entry:
            entry = self.noted_session(item)
        name = item.get("_name") or id_
        if kind == "device" and entry and id_ in test["device"]:
            return Step(self.env, f"{DEVICES}/{id_}", f"device {id_}", entry)
        if kind == "usage-session" and entry and _id(item, "_device") in test["device"]:
            device = _id(item, "_device")
            label = f"session of {device} from {str(item.get('_startTime'))[:16].replace('T', ' ')}"
            return Step(self.site, f"{OF_DEVICES}/{device}/usage-sessions/{id_}", label, entry)
        if kind == "device-alert" and _id(item, "_device") in test["device"]:
            path = f"{OF_DEVICES}/{_id(item, '_device')}/alerts/{id_}"
            return Step(self.site, path, f"alert {name} of the test device")
        if kind == "patient-alert" and _id(item, "_patient") in test["patient"]:
            path = f"{PATIENTS}/{_id(item, '_patient')}/alerts/{id_}"
            return Step(self.site, path, f"alert {name} of the artificial patient")
        if kind == "generic-entity":
            owned = _id(item, "_ownerOrganization")
            connection = self.site if owned else self.env  # who made it may delete it
            at_home = owned in self.ids("organization")
            if entry and entry["name"] == name and (at_home or not owned):
                return Step(connection, f"{path}/{id_}", f"record {name}", entry)
            # Only the ready-made plugin of an algorithm makes records. This is how it names them.
            source = {v.get("id") for v in item.values() if isinstance(v, dict)}
            results = {f"Result {i[:8]}" for i in source & test["generic-entity"]}
            if at_home and self.entries("plugin") and name in results:
                label = f"record {name}, which the plugin made from the test data"
                return Step(connection, f"{path}/{id_}", label)
        return None

    def patients(self):
        steps = []
        if self.site and self.unanswered("patient") and self.ids("organization"):
            mine = {"_ownerOrganization.id": {"in": sorted(self.ids("organization"))}}
            known = self.ids("patient")
            for id_, item in _items([self.site], PATIENTS, mine).items():
                full = _full_name(item)
                if id_ not in known and TEST_PATIENT.fullmatch(full):
                    self.unclear(f"the patient {full}", "“First data”")
        for item in self.entries("patient"):
            live = (
                _gone(self.site, f"{PATIENTS}/{item['id']}") if item["id"] and self.site else None
            )
            if live:
                full = _full_name(live)
                home = _id(live, "_ownerOrganization") in self.ids("organization")
                if not home or not TEST_PATIENT.fullmatch(full):
                    self.stop(
                        f"the patient {full} is not an artificial patient of this project any more"
                    )
                label = f"artificial patient {full}"
                steps.append(Step(self.site, f"{PATIENTS}/{item['id']}", label, item))
        return steps

    def hanging(self, steps, only=("device", "patient")):
        """What other templates have on the test device or the artificial patient."""
        ours = {step.path.rsplit("/", 1)[1] for step in steps}
        for kind in only:
            for id_ in {s.entry["id"] for s in steps if s.entry and s.entry["kind"] == kind}:
                same = {f"_{kind}.id": {"eq": id_}}
                both = self.connections
                places = [
                    ("sessions", USED_IN["usage-session"], same, both),
                    ("alerts", USED_IN[f"{kind}-alert"], same, both),
                ]
                if kind == "patient":
                    places += [("devices", DEVICES, same, both), *self.records_about_patient(id_)]
                for word, path, filters, connections in places:
                    if _items(connections, path, filters).keys() - ours:
                        self.stop(f"the test {kind} has {word} that this project did not make")

    def records_about_patient(self, id_):
        """[("records", path, filters, logins)] for the fields that can refer to a patient.

        BioT refuses the manufacturer's login a filter by a field with personal data (`phi`). The
        test patient belongs to the test organization, so the login of that organization answers.
        """
        found = []
        for template, field in self.fields_about_patients():
            path, filters = self.stored_with(template)
            filters = {**filters, f"{field['name']}.id": {"eq": id_}}
            connections = [self.site] if field.get("phi") else self.connections
            found.append(("records", path, filters, connections))
        return found

    def fields_about_patients(self):
        """[(template, field)] of the records that can refer to a patient."""
        patients = {i for i, t in self.live.items() if t["entityTypeName"] == "patient"}
        return [
            (template, field)
            for template in self.live.values()
            if template["entityTypeName"] == "generic-entity"
            for field in template["customAttributes"]
            if patients
            & set(
                (field.get("referenceConfiguration") or {}).get("validTemplatesToReference") or []
            )
        ]

    def unseen(self, steps):
        """What to say about records that may point to the test patient, and no login can tell.

        A field with personal data is hidden from the manufacturer's login, and the other login
        sees only its own organization. BioT refuses to delete a patient that is in use.
        """
        if not any(s.entry and s.entry["kind"] == "patient" for s in steps):
            return []
        hidden = {}
        for template, field in self.fields_about_patients():
            if field.get("phi") and template["name"] not in hidden:
                path, filters = self.stored_with(template)
                more = self.env.count(path, filters) - self.site.count(path, filters)
                hidden[template["name"]] = (more, template["displayName"])
        named = [f"{n} record{'s' * (n != 1)} of {title}" for n, title in hidden.values() if n > 0]
        if not named:
            return []
        return [
            f"this login does not see whom other records are about: {', '.join(named)}. If one is "
            f"about the artificial patient, BioT refuses to delete the patient, and the deletion "
            f"stops there"
        ]

    def again(self, kind, steps, organization=None):
        """The reasons that came up since the look, directly before one of the steps."""
        self.reasons, self.live = [], self.templates_now()
        if organization:
            self.held(organization, steps)
        else:
            self.hanging(steps, (kind,))
        return self.reasons

    def version(self):
        """Of the records API. Asked once."""
        if self._version is None:
            self._version = self.env.generic_entities(list(self.live.values()))
        return self._version

    def stored_with(self, template):
        """(path, filters) of the search for everything of this template."""
        if template["entityTypeName"] == "generic-entity":
            return records_paths(self.version(), template)[1:]
        return USED_IN[template["entityTypeName"]], {"_templateId": {"eq": template["id"]}}

    def records_of(self, mine):
        """Every record with this filter, of any template."""
        generic = [t for t in self.live.values() if t["entityTypeName"] == "generic-entity"]
        if not generic:
            return {}
        if self.version() == "v1":
            return _items(self.connections, RECORDS, mine)
        found = {}
        for template in generic:  # V3 has no search over all templates
            _, path, filters = records_paths(self.version(), template)
            found |= _items(self.connections, path, {**filters, **mine})
        return found

    def held(self, organization, steps):
        """An organization goes only when it holds nothing but what the list has."""
        item, live = organization
        ours = {step.path.rsplit("/", 1)[1] for step in steps}
        mine = {"_ownerOrganization.id": {"eq": item["id"]}}
        for word, path in (
            ("device", DEVICES),
            ("session", USED_IN["usage-session"]),
            ("record", None),
            ("patient", PATIENTS),
            ("caregiver", CAREGIVERS),
        ):
            found = _items(self.connections, path, mine) if path else self.records_of(mine)
            others = len(found.keys() - ours)
            if others:
                self.stop(
                    f"the organization {item['name']} also holds {others} "
                    f"{word}{'s' if others > 1 else ''} that this project did not make"
                )
        users = _items(self.connections, USERS, mine)
        others = users.keys() - {_id(live, "_primaryAdministrator")}
        if others:
            self.stop(
                f"the organization {item['name']} has {len(others)} more "
                f"user{'s' if len(others) > 1 else ''} than its administrator"
            )
        admin = users.get(_id(live, "_primaryAdministrator")) or {}
        self.users += [admin["_email"].lower()] if admin.get("_email") else []
        about = f", {admin['_email']}" if admin.get("_email") else ""
        label = f"organization {item['name']} with its administrator{about}"
        return Step(self.env, f"{ORGANIZATIONS}/{item['id']}", label, item)

    def exists(self, organization):
        return _gone(self.env, f"{ORGANIZATIONS}/{organization}") is not None

    def need_site(self):
        """Without the right login, test data would look as if it was gone."""
        kinds = ("patient", "usage-session", "generic-entity")
        data = [o for kind in kinds for o in self.entries(kind)]
        organizations = self.ids("organization")
        there = [i for i in organizations if self.exists(i)]
        if not there:  # its users went with it, so the login does not work any more
            self.site, self.connections = None, [self.env]
            return
        if not data:
            return
        if not self.site:
            self.stop(
                "the test data needs the login of the test organization's administrator. Enter it "
                "in “First data”"
            )
            return
        mine = {"_ownerOrganization.id": {"in": sorted(there)}}
        if not _items([self.site], USERS, mine):
            self.stop("the administrator's login is of another organization than the test data")

    def what_stays(self, templates):
        for item in self.entries("patient-attributes"):
            names = ", ".join(item.get("attributes") or []) or item["name"]
            self.stays.append(f"the fields on the Patient template: {names}")
        mine = our_templates(self.record)
        views = {o["name"] for o in self.entries("portal-view")}
        if any(name.split("/")[1] not in mine for name in views):
            self.stays.append("the portal pages of the patient, as they are now")
        files = len(self.entries("file"))
        if files:
            self.stays.append(f"{files} uploaded test file{'s' if files > 1 else ''}")
        if self.entries("usage-session") or self.entries("device"):
            self.stays.append("any artificial measurements, because BioT keeps them")
        if templates:
            self.stays.append(
                "the table names in the Analytics DB, if you use it. New tables get a number "
                "after their name"
            )

    def look(self):
        try:
            templates = self.templates()
        except StartAgainError as reason:
            self.stop(str(reason))
            return Found([], [], self.reasons)
        self.need_site()
        if self.reasons:
            return Found([], [], self.reasons)
        organizations = self.organizations()
        steps = self.plugins() + self.entities(templates) + self.patients()
        self.hanging(steps)
        live, names = {t["name"] for t in self.live.values()}, {t["name"] for t in templates}
        # A role template that somebody deleted leaves its rule behind, which is still ours.
        names |= {o["name"].removesuffix("_role") for o in self.entries("access-condition")} - live
        try:
            rules = limits(self.env, self.record, names)
        except StartAgainError as reason:
            self.stop(str(reason))
            rules = []
        for kind, id_ in rules:
            entry = find(self.record, "access-rule" if kind == "rules" else "access-condition", id_)
            word = "access rule" if kind == "rules" else "condition of the access rule"
            steps.append(Step(self.env, f"{access.CONTROL}/{kind}/{id_}", f"{word} {id_}", entry))
        for template in templates:
            entry = find(self.record, "template", template["name"])
            added = {a["name"] for a in template["customAttributes"]}
            added -= set(entry.get("attributes", added))
            label = f"template {template['displayName']} ({template['name']})"
            if added:
                label += f", with fields that were added in the Console: {', '.join(sorted(added))}"
            path = f"{TEMPLATES}/{template['id']}"
            steps.append(Step(self.env, path, label, entry, self.stored_with(template)))
        for number, step in enumerate(steps):
            kind = step.entry and step.entry["kind"]
            if kind in ("device", "patient"):
                steps[number] = step._replace(check=partial(self.again, kind, steps))
        for organization in organizations:
            step = self.held(organization, steps)
            check = partial(self.again, "organization", steps, organization)
            steps.append(step._replace(check=check))
        if any(step.connection is None for step in steps):
            self.stop("the list has data of an organization whose login is missing")
        self.what_stays(templates)
        claimed = len([step for step in steps if step.entry and step.entry.get("claimed")])
        checks = [*self.unseen(steps)]
        if claimed:
            checks.append(
                f"{claimed} of these objects are in the list because a loaded file names them, and "
                f"that file was not saved on this computer. Make sure that each one is yours"
            )
        steps = [step._replace(label=_shown(step)) for step in steps]
        stays = [one_line(line) for line in self.stays]
        return Found(steps, stays, self.reasons, self.users, checks)


def look(env, site, store):
    """What starting again deletes, what stays, and what is in the way."""
    record = store.record(env.url)
    if not record["objects"]:
        return Found([], [], [])
    profile = store.load("solution-profile")
    prefix = blueprint.settled(profile, record).get("naming", {}).get("prefix") if profile else None
    return Looker(env, site, record, prefix).look()


def delete(env, store, steps, say=print):
    """Delete these, one after the other. The record says at any time what is left."""
    profile, record = store.load("solution-profile"), store.record(env.url)
    if profile:  # the record is about to forget what this model was applied with
        store.save("solution-profile", blueprint.settled(profile, record))
    for number, step in enumerate(steps, 1):
        say(f"[{number}/{len(steps)}] deleting {step.label}")
        rest = f"{number - 1} are deleted and {len(steps) - number + 1} are left"
        try:
            new = step.check() if step.check else []
        except ApiError as error:
            raise StartAgainError(
                f"BioT did not answer a question about {step.label}: {error}. {rest}. Look at the "
                f"list again to go on"
            ) from error
        if new:
            raise StartAgainError(f"{new[0]}. That is new since you looked. {rest}")
        try:
            _delete(env, step)
        except ApiError as error:
            why = ""
            if step.entry and step.entry["kind"] == "patient":
                why = (
                    " Probably a record of another product points to this patient. Take it off "
                    "that record, or delete the record."
                )
            raise StartAgainError(
                f"BioT refused to delete {step.label}: {error}.{why} {rest}. Look at the list "
                f"again to go on"
            ) from error
        if step.entry:
            _forget(record, step.entry)
            store.save("deployment-record", record)
        if step.entry and step.entry["kind"] == "device":
            shutil.rmtree(certificate_folder(env.url, step.entry["id"]), ignore_errors=True)


def _delete(env, step):
    if step.stored and env.count(*step.stored):
        raise StartAgainError(
            f"{step.label} is in use again since you looked at the list. Look at it again"
        )

    def landed(_):
        return True if _is_gone(step) else None

    try:
        step.connection.write("DELETE", step.path, None, landed)
    except ApiError as error:
        if error.status != 404 or not _is_gone(step):  # else somebody was faster
            raise


def _is_gone(step):
    return step.connection.try_get(step.path)[0] == 404


def _forget(record, entry):
    remove(record, entry["kind"], entry["name"])
    if entry["kind"] == "template":
        for item in [o for o in record["objects"] if o["kind"] == "portal-view"]:
            if item["name"].split("/")[1] == entry["name"]:
                remove(record, item["kind"], item["name"])


def still_there(env, record):
    """The record without the templates, plugins and organizations that BioT does not have."""
    live = {template["id"] for template in env.templates()}
    paths = {"plugin": PLUGINS, "organization": ORGANIZATIONS, "device": DEVICES}
    kept = {**record, "objects": list(record["objects"])}
    for item in record["objects"]:
        if item["kind"] == "template":
            there = not item["id"] or item["id"] in live
        elif item["kind"] in paths and item["id"]:
            there = _gone(env, f"{paths[item['kind']]}/{item['id']}") is not None
        else:
            there = True
        if not there:
            _forget(kept, item)
    if not our_templates(kept):  # what was stored with them cannot be there without them
        stays = ("patient-attributes", "organization", "portal-view")
        kept["objects"] = [o for o in kept["objects"] if o["kind"] in stays]
    return kept


def fresh(project, store, address, empty):
    """The project after the deletion: with its answers and plugins, or with nothing.

    What stays in BioT stays in the record too, so that the engine knows it as its own later.
    """
    profile, record, state = store.load("solution-profile"), store.record(address), store.state()
    kept = [o for o in record["objects"] if o["kind"] == "patient-attributes"]
    adopted = [o for o in record["objects"] if o["kind"] == "organization" and not _made(o)]
    if profile:
        profile = blueprint.settled(profile, record)
    names = ("plan", "deployment-record", "milestones", handover.FOLDER, extend.FOLDER)
    saving.move_aside(project, store, None if empty else names)
    if profile and not empty:
        store.save("solution-profile", profile)
    known = {key: state[key] for key in ("apiUrl", "capabilities") if key in state}
    first = {k: v for k, v in state["milestones"].items() if k == "M1"}
    if "loadedFrom" in state and not empty:  # the code of its plugins is still here
        known["loadedFrom"] = state["loadedFrom"]
    store.save("milestones", {"schemaVersion": 1, **known, "milestones": first})
    if kept := kept + adopted:
        after = {"schemaVersion": 1, "apiUrl": address, "objects": [], "warnings": []}
        for item in kept:
            put(after, item)
        store.save("deployment-record", {**after, "starterRoles": True})
