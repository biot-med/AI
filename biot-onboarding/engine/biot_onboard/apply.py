"""Ordered, rate-limited, resumable execution of a plan (OB-06, OB-07, OB-13, OB-15, OB-17)."""

import copy

from biot_onboard import access, lint
from biot_onboard import model as m
from biot_onboard.env import ApiError, BiotError, WriteUnclear
from biot_onboard.plan import (
    PATIENT,
    WRITES,
    PlanError,
    desired_actions,
    find_view,
    is_ours,
    live_templates,
    seal,
    shows_columns,
    template_ids,
    wanted_bodies,
    with_required,
)
from biot_onboard.record import find, now, our_templates, put, remove

TEMPLATES = "/settings/v1/templates"
TABLE_TAKEN = "TEMPLATE_ANALYTICS_DB_NAME_ALREADY_IN_USE"
SHOWN = {"type": "CONST", "value": True}  # how BioT marks a column that is always shown


class ReadBackMismatch(BiotError):
    """The write was accepted, but the live object is not what the plan says."""


def refuse_unless_ready(plan, api_url, confirm_permanent):
    """Every reason not to start, checked before the first call."""
    if plan["hash"] != seal(plan):
        raise PlanError("the plan file was changed after it was made. Run plan again")
    if plan["apiUrl"] != api_url:
        raise PlanError(f"the plan was made for {plan['apiUrl']}, not for {api_url}")
    errors = lint.errors(plan["findings"])
    if errors:
        raise PlanError(f"the plan has {len(errors)} lint errors. Fix them and run plan again")
    conflicts = [a for a in plan["actions"] if a["kind"] == "conflict"]
    if conflicts:
        details = "; ".join(f"{a['target']}: {a['reason']}" for a in conflicts)
        raise PlanError(f"the plan conflicts with the environment: {details}")
    if plan["permanent"] and not confirm_permanent:
        raise PlanError(
            f"{len(plan['permanent'])} choices cannot change later. Read them in the plan, then "
            f"add --confirm-permanent"
        )


class Applier:
    """Runs a plan. Safe to run again: it reads the environment first and does what is left."""

    def __init__(self, env, store, say=lambda line: None):
        self.env, self.store, self.say = env, store, say
        self.record = store.record(env.url)

    def run(self, plan, confirm_permanent=False, patient_template=False):
        """Returns the actions that were left out because they need the Patient template flag."""
        refuse_unless_ready(plan, self.env.url, confirm_permanent)
        self.live = {t["name"]: t for t in live_templates(self.env, self.record)}
        self.capabilities = plan["capabilities"]
        self._check_analytics_db()
        remaining = self._remaining(plan)
        self.record["capabilities"] = self.capabilities
        if not our_templates(self.record):
            self.record["starterRoles"] = True
        self.record["warnings"] = plan["findings"]
        if plan["permanent"]:
            self.record.setdefault("permanentConfirmedAt", now())
        self._save()
        left_out, unclear = [], None
        for number, action in enumerate(remaining, 1):
            if action["target"] == PATIENT and not patient_template:
                left_out.append(action)
                continue
            self.say(f"[{number}/{len(remaining)}] {action['kind']} {action['target']}")
            try:
                getattr(self, f"_{action['kind']}")(action)
            except WriteUnclear as error:
                if action["kind"] != "create_rule":
                    raise
                unclear = error  # nothing else waits for a rule
        if unclear:
            raise unclear
        return left_out

    def _remaining(self, plan):
        """What is still to do. It must be part of the plan the customer saw."""
        live = list(self.live.values())
        actions, _ = desired_actions(self.env, plan["model"], live, self.record, self.capabilities)
        conflicts = [a["target"] for a in actions if a["kind"] == "conflict"]
        approved = {(a["id"], a.get("hash")) for a in plan["actions"]}
        todo = [a for a in actions if a["kind"] in WRITES]
        if conflicts or any((a["id"], a["hash"]) not in approved for a in todo):
            raise PlanError("the environment changed since the plan was made. Run plan again")
        self._settle(plan["model"], actions)
        return todo

    def _settle(self, model, actions):
        """Complete the entries of writes that landed after an earlier run had stopped."""
        done = {a["target"] for a in actions if a["kind"] == "skip"}
        bodies = wanted_bodies(model, self.capabilities, self.live.values())
        for item in self.record["objects"]:
            if item["state"] != "pending":
                continue
            template = self.live.get(item["name"]) if item["kind"] == "template" else None
            if template and is_ours(self.record, template, bodies.get(item["name"])):
                item["id"] = template["id"]
                item["analyticsTable"] = _table(template)
                item["attributes"] = [a["name"] for a in template["customAttributes"]]
                item["state"] = "verified"
            elif item["kind"] != "template" and item["name"] in done:
                item["state"] = "verified"

    def _save(self):
        self.store.save("deployment-record", self.record)

    def _note(self, kind, name, action, state, live=None, status=None, problems=(), **fields):
        """Record the object. It is noted as pending before the write, so a crash loses nothing."""
        item = {
            **(find(self.record, kind, name) or {"id": None}),
            "kind": kind,
            "name": name,
            "requestHash": action["hash"],
            "state": state,
            "readBack": list(problems),
            "writtenAt": now(),
            "httpStatus": status,
            **fields,
        }
        if live:
            item["id"] = live["id"]
        if action.get("entityType"):
            item["entityType"] = action["entityType"]
        put(self.record, item)
        self._save()

    def _finish_template(self, action, status, live, problems, kind="template"):
        state = "mismatch" if problems else "verified"
        attributes = [a["name"] for a in live["customAttributes"]]
        if kind == "patient-attributes":
            earlier = find(self.record, kind, action["target"]).get("attributes", [])
            added = [a["name"] for a in action["attributes"]]
            attributes = [name for name in attributes if name in {*earlier, *added}]
        fields = {"analyticsTable": _table(live), "attributes": attributes}
        self._note(kind, action["target"], action, state, live, status, problems, **fields)
        self.live[live["name"]] = live
        if problems:
            raise ReadBackMismatch(f"{action['target']} was written, but {'; '.join(problems)}")
        self._check_analytics_db()

    def _check_analytics_db(self):
        """A template change must never take the Analytics DB out of sync."""
        key = "activationState"
        before = (self.capabilities.get("analyticsDb") or {}).get(key)
        if before is None:
            return
        after = self.env.get("/dms/v1/analytics/db/state").get(key)
        if after != before:
            raise BiotError(f"the Analytics DB went from {before} to {after}. Nothing more is sent")

    def _create_template(self, action):
        name = action["target"]
        body = m.resolve(action["body"], template_ids(self.live.values()))
        earlier = copy.deepcopy(find(self.record, "template", name))
        attributes = [a["name"] for a in body["customAttributes"]]
        self._note("template", name, action, "pending", attributes=attributes)

        def same_name():
            """A template with this name, if it is exactly the one that was sent."""
            filters = {"name": {"in": [name]}, "entityTypeName": {"in": [action["entityType"]]}}
            for found in self.env.search(TEMPLATES, filter=filters, limit=1)["data"]:
                live = self.env.template(found["id"])
                if is_ours(self.record, live, body):
                    return live
            return None

        def landed(answer):
            return self.env.template(answer["id"]) if answer else same_name()

        try:
            status, live = self._send_template(body, landed)
        except ApiError as refusal:
            # An earlier attempt without an answer may have landed in the meantime.
            live = same_name() if earlier else None
            if live is None:
                remove(self.record, "template", name)
                if earlier:
                    put(self.record, earlier)
                self._save()
                raise
            status = refusal.status
        missing, permanent, cosmetic = m.template_differences(body, live)
        problems = [f"{a['name']} is missing" for a in missing] + permanent + cosmetic
        self._finish_template(action, status, live, problems)

    def _send_template(self, body, landed):
        """BioT keeps the Analytics DB name of a deleted template. Then the next name is used."""
        for number in range(2, 10):
            try:
                return self.env.write("POST", TEMPLATES, body, landed)
            except ApiError as refusal:
                if refusal.code != TABLE_TAKEN:
                    raise
            table = f"{body['name']}_{number}"
            body = {**body, "analyticsDbConfiguration": {"name": table}}
            self.say(f"A deleted template had this name. The table is now {table}")
        return self.env.write("POST", TEMPLATES, body, landed)

    def _add_attributes(self, action):
        """One update that keeps everything on the template and adds what is missing (OB-16)."""
        patient = action["target"] == PATIENT
        if patient:
            template = next(t for t in self.live.values() if t["entityTypeName"] == PATIENT)
        else:
            template = self.live[action["target"]]
        additions = m.resolve(action["attributes"], template_ids(self.live.values()))
        kind = "patient-attributes" if patient else "template"
        self._note(kind, action["target"], action, "pending", template)
        wanted = {attribute["name"] for attribute in additions}
        before = template

        def body():
            """Built from a new read right before each attempt: others may change the template."""
            nonlocal before
            before = self.env.template(template["id"])
            self.store.back_up(template["name"], before)
            return m.superset_body(before, additions)

        def landed(answer):
            live = self.env.template(template["id"])
            present = {attribute["name"] for attribute in live["customAttributes"]}
            return live if wanted <= present else None

        path = f"{TEMPLATES}/{template['id']}"
        status, live = self.env.write("PUT", path, body, landed)
        problems = [f"{n} changed or is gone" for n in m.changed_by_update(before, live)]
        by_name = {attribute["name"]: attribute for attribute in live["customAttributes"]}
        for attribute in additions:
            permanent, cosmetic = m.attribute_differences(attribute, by_name[attribute["name"]])
            problems += permanent + cosmetic
        self._finish_template(action, status, live, problems, kind=kind)

    def _create_rule(self, action):
        """The condition, then the rule. A refusal is noted, and the rest of the plan goes on."""
        name = action["target"]
        try:
            problem = self._set_rule(action)
        except ApiError as refusal:
            if not 400 <= refusal.status < 500:
                raise
            problem = f"{refusal.status} {refusal.code or ''}".strip()
        if problem:
            self._note("access-rule", name, action, "refused", problems=[problem])
            self.say(f"The rule {name} is not active: {problem}. Run plan to see what to do")

    def _set_rule(self, action):
        """Returns why the rule is not active, or None.

        It refuses one harmless call at first, then all. BioT runs a rule without a condition on the
        calls of every user, also on the one that switches it off.
        """
        wanted, rule = action["body"]["condition"], action["body"]["rule"]
        condition = self._access_object(
            action, "access-condition", "conditions", wanted, access.same_condition
        )
        if not access.same_condition(wanted, condition):
            return f"the condition {wanted['id']} is not what was sent"
        self._note("access-condition", wanted["id"], action, "verified", condition)
        trial = access.with_calls(rule, (access.TRIAL,))
        live = self._access_object(action, "access-rule", "rules", trial, access.same_aim)
        if access.conditions(live) and not access.same_aim(rule, live):
            self._note("access-rule", rule["id"], action, "verified", live)
            self.say(f"The rule {rule['id']} was changed in the Console, so it stays")
            return None
        if not access.conditions(live):
            live = self._switch_off(rule, live)
        for step in (trial, rule):
            if access.same_aim(rule, live) and not access.calls_on(step) <= access.calls_on(live):
                live = self._switch(step, live)
            if not access.same_aim(rule, live):
                self._switch_off(rule, live)
                return "it came back without its condition, so it is switched off"
        missing = sorted(access.calls_on(rule) - access.calls_on(live))
        problems = [f"BioT did not take {', '.join(missing)}"] if missing else []
        state = "mismatch" if problems else "verified"
        self._note("access-rule", rule["id"], action, state, live, problems=problems)
        self.say(f"The rule {rule['id']} is set. Give it a few minutes to work everywhere in BioT")
        return None

    def _switch(self, rule, live):
        """Give the rule these calls and return what BioT holds then.

        BioT 2.4.2 answers 500 when an update names a call that the rule has already. So the rule
        loses its calls first. That also shows whether an update keeps the condition.
        """
        if live.get("apiExecutionPoints"):
            live = self._send_rule(access.with_calls(rule, ()))
            if not access.same_aim(rule, live):
                return live
        return self._send_rule(rule)

    def _send_rule(self, rule):
        def calls(of):
            return {(p["apiId"], p["enabled"]) for p in of.get("apiExecutionPoints") or []}

        def landed(answer):
            live = self.env.access_object("rules", rule["id"])
            return live if live and (answer or calls(live) == calls(rule)) else None

        body = {key: value for key, value in rule.items() if key != "id"}
        path = f"{access.CONTROL}/rules/{rule['id']}"
        return self.env.write("PATCH", path, body, landed)[1]

    def _switch_off(self, rule, live):
        """A rule without calls does nothing."""
        try:
            live = self._send_rule(access.with_calls(rule, ()))
        except (ApiError, WriteUnclear):
            pass
        if access.calls_on(live):
            raise ReadBackMismatch(
                f"the rule {rule['id']} lost its condition and could not be switched off. It "
                f"refuses changes to every user of this environment. Turn it off now in the BioT "
                f"Console, under Access Control, or ask BioT support to do it at once"
            )
        return live

    def _access_object(self, action, kind, place, body, same):
        """The live condition or rule. It is created when it is not there."""
        name = body["id"]
        live = self.env.access_object(place, name)
        if live is not None:
            return live
        earlier = copy.deepcopy(find(self.record, kind, name))
        self._note(kind, name, action, "pending")

        def landed(answer):
            return self.env.access_object(place, name)

        try:
            return self.env.write("POST", f"{access.CONTROL}/{place}", body, landed)[1]
        except ApiError:
            # An earlier attempt without an answer may have landed in the meantime.
            live = landed(None) if earlier else None
            if live is not None and same(body, live):
                return live
            remove(self.record, kind, name)
            if earlier:
                put(self.record, earlier)
            self._save()
            raise

    def _configure_view(self, action):
        view, columns = action["body"], action["body"]["columns"]
        template = self.live[action["target"].split("/")[1]]
        listed = self.env.portal_views(view["portal"])
        found = find_view(listed, template["id"], view["view"])
        if not found:
            raise BiotError(f"BioT has no {view['view']} view for {template['name']}")
        body = _view_body(self.env.portal_view(view["portal"], found["id"]), columns)
        self._note("portal-view", action["target"], action, "pending", found)

        def landed(answer):
            live = self.env.portal_view(view["portal"], found["id"])
            return live if shows_columns(live, columns) else None

        portal = found["portalType"]
        path = f"/settings/v1/portal-builder/{portal}/views/{found['id']}"
        status, live = self.env.write("PUT", path, body, landed)
        done = {"live": live, "status": status, "attributes": columns}
        self._note("portal-view", action["target"], action, "verified", **done)


def _table(template):
    return (template.get("analyticsDbConfiguration") or {}).get("name")


def _view_body(view, columns):
    """The update replaces the whole layout, so everything else is sent back as it is."""
    groups, chosen = {}, {}
    columns = with_required(view, columns)
    for group in view.get("attributes") or []:
        shown = {item["name"]: item for item in group["selected"]}
        for offer in group.get("attributes") or []:
            new = {"name": offer["name"], "basePath": offer["basePath"], "display": SHOWN}
            item = shown.get(offer["name"], new)
            groups.setdefault(offer["name"], (group.get("classification"), item))
    unknown = [name for name in columns if name not in groups]
    if unknown:
        raise BiotError(f"the view does not offer {', '.join(unknown)}")
    for name in columns:
        classification, item = groups[name]
        chosen.setdefault(classification, []).append(item)
    body = {
        "attributes": [
            {**({"classification": name} if name else {}), "selected": items}
            for name, items in chosen.items()
        ]
    }
    for section in ("measurements", "tabs"):
        selected = (view.get(section) or {}).get("selected")
        if selected is not None:
            body[section] = selected
    return body


def create_organization(env, store, name, admin, apply=False, say=lambda line: None, adopt=False):
    """Create an organization. BioT emails an invitation to its administrator (OB-35).

    `adopt` records one that exists already, when `admin` is its administrator. It writes nothing
    to BioT.
    """
    record = store.record(env.url)
    path = "/organization/v1/organizations"

    def existing():
        found = env.search(path, filter={"_name": {"eq": name}}, limit=1)["data"]
        return found[0] if found else None

    def is_new(organization):
        """After an unclear answer, only the administrator shows whose organization it is."""
        user_id = (organization.get("_primaryAdministrator") or {}).get("id")
        user = env.get(f"/organization/v1/users/organizations/{user_id}") if user_id else {}
        return (user.get("_email") or "").lower() == admin["email"].lower()

    def item(id_, state, **more):
        """The record holds no email address: the hash covers the name only."""
        return {
            "kind": "organization",
            "name": name,
            "id": id_,
            "requestHash": m.digest({"_name": name}),
            "state": state,
            "readBack": [],
            "writtenAt": now(),
            **more,
        }

    live = existing()
    if adopt:
        if not live or not is_new(live):
            raise PlanError(f"there is no organization {name} with this administrator")
        ours = find(record, "organization", name) or {}
        own = {"created": True} if ours.get("created") and ours["id"] == live["_id"] else {}
        put(record, item(live["_id"], "verified", **own))
        store.save("deployment-record", record)
        say(f"{name} is now part of this project. Nothing was sent to BioT")
        return live["_id"]
    if live:
        ours = find(record, "organization", name)
        if ours and (ours["id"] == live["_id"] if ours["id"] else is_new(live)):
            # Without an id, the answer to our own call was unclear. A loaded file is no such call.
            made = {} if ours["id"] or ours.get("claimed") else {"created": True}
            put(record, {**ours, **made, "id": live["_id"], "state": "verified"})
            store.save("deployment-record", record)
            say(f"{name} exists already. No email is sent")
            return live["_id"]
        raise PlanError(
            f"an organization {name} exists, and this project did not create it. If it is yours, "
            f"use --adopt"
        )
    say(f"this creates the organization {name} and sends an invitation email to {admin['email']}")
    if not apply:
        return None
    template = next(t for t in env.templates() if t["entityTypeName"] == "organization")
    body = {
        "_name": name,
        "_templateId": template["id"],
        "_primaryAdministrator": {
            "_name": {"firstName": admin["firstName"], "lastName": admin["lastName"]},
            "_email": admin["email"],
            "_employeeId": admin["employeeId"],
        },
    }
    put(record, item(None, "pending"))
    store.save("deployment-record", record)

    def landed(answer):
        if answer:
            return env.get(f"{path}/{answer['_id']}")
        found = existing()
        return found if found and is_new(found) else None

    try:
        status, live = env.write("POST", path, body, landed)
    except ApiError:
        remove(record, "organization", name)
        store.save("deployment-record", record)
        raise
    put(record, item(live["_id"], "verified", created=True, httpStatus=status))
    store.save("deployment-record", record)
    return live["_id"]
