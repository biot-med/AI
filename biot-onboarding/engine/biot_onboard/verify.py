"""Milestone checks M1 to M12. Read-only. None pages through the device list."""

from datetime import datetime, timedelta, timezone
from functools import cached_property

from biot_onboard import model as m
from biot_onboard.env import ApiError, records_paths
from biot_onboard.plan import desired_actions, is_ours, keep_names, live_templates
from biot_onboard.record import our_templates

TITLES = {
    "M1": "Signed in, version and add-ons detected",
    "M2": "Data model applied and matching the plan",
    "M3": "First organization and first users exist",
    "M4": "First device registered",
    "M5": "First status received",
    "M6": "First usage session completed",
    "M7": "First measurement stored",
    "M8": "Portal views configured",
    "M9": "First plugin deployed and seen to fire",
    "M10": "First dashboard query answers",
    "M11": "First data from a real device",
    "M12": "Promotion prepared",
}
NEXT_ACTION = {
    "M1": "run connect",
    "M2": "run plan, then apply --apply",
    "M3": "run organization, then accept the invitation",
    "M4": "run simulate --apply, or register a device",
    "M5": "send a status message from the device",
    "M6": "start and finish a usage session",
    "M7": "send a measurement in a session",
    "M8": "configure the portal views, then run confirm M8",
    "M9": "deploy a plugin, see it fire, then run confirm M9",
    "M10": "open a dashboard on the Analytics DB, then run confirm M10",
    "M11": "connect your own device, then run confirm M11",
    "M12": "prepare the promotion, then run confirm M12",
}
# Other words for a product that is software. The ids stay the same for everyone.
APP_TITLES = {
    "M4": "First app installation registered",
    "M6": "First session of the app completed",
    "M11": "First data from your own app",
}
APP_NEXT = {
    "M4": "run simulate --apply, or register an installation of your app",
    "M11": "connect your own app, then run confirm M11",
}
RECORD_TITLES = {
    "M4": "First shared record stored, such as a version",
    "M6": "First result stored",
    "M11": "First result from your own software",
}
RECORD_NEXT = {
    "M4": "run simulate --apply, or create the first version",
    "M6": "run simulate --apply, or store the first result",
    "M11": "store a result from your own software, then run confirm M11",
}
MANUFACTURER = "00000000-0000-0000-0000-000000000000"
SAMPLE = 10
FIRST_DATA = ("M4", "M5", "M6", "M7")
# These need the user's word today. M9 to M11 get their own checks with the parts that produce them.
CONFIRMED_BY_USER = ("M8", "M9", "M10", "M11", "M12")


def _with_role(model, role):
    return [
        (entity["key"], attribute["key"])
        for entity in model["entities"]
        for attribute in entity.get("attributes", [])
        if attribute.get("role") == role
    ]


def _shared_records(model):
    return [e for e in model["entities"] if e["kind"] == "record" and e["scope"] == "global"]


def _results(model):
    """Records of an organization that follow from another one, such as the result of an analysis.

    Without such a chain, every record counts.
    """
    records = [e for e in model["entities"] if e["kind"] == "record"]
    own = {e["key"] for e in records if e["scope"] == "organization"}
    chained = [
        e
        for e in records
        if e["key"] in own
        and any(r.get("required") and r["to"] in own for r in e.get("references", []))
    ]
    return chained or [e for e in records if e["key"] in own] or records


def _device_status(model):
    kinds = {entity["key"]: entity["kind"] for entity in model["entities"]}
    return [key for key, _ in _with_role(model, "status") if kinds[key] == "device"]


def not_needed(model):
    """{milestone: reason} for what this model can never reach, because it has no such part."""
    result = {}
    device = m.has_device(model)
    if not device and not _shared_records(model):
        result["M4"] = "this model has no device and no shared record"
    if not device:
        result["M5"] = "this model has no device"
    elif not _device_status(model):
        result["M5"] = "this model has no status values"
    if not _with_role(model, "measurement"):
        result["M7"] = "this model has no measurements"
    elif not device:
        result["M7"] = "BioT stores measurements only for a device, and this model has none"
    return {name: f"not needed, {reason}" for name, reason in result.items()}


def milestones(model=None, product="device"):
    """[{id, title, next, needed}] in the words of this product. Without a model: for a device."""
    titles, following, spare = dict(TITLES), dict(NEXT_ACTION), {}
    if model:
        spare = not_needed(model)
        if not m.has_device(model):
            titles, following = titles | RECORD_TITLES, following | RECORD_NEXT
        elif product == "app":
            titles, following = titles | APP_TITLES, following | APP_NEXT
    return [
        {"id": name, "title": title, "next": following[name], "needed": name not in spare}
        for name, title in titles.items()
    ]


def data_kind(model):
    return "device" if m.has_device(model) else "records"


def reached(state, model=None):
    """{milestone: entry} of what still counts.

    The model can get its first device, or lose its last one. What was reached with records then
    says nothing about a device, and the other way round.
    """
    return {
        name: entry
        for name, entry in state["milestones"].items()
        if name not in FIRST_DATA
        or not model
        or (
            entry.get("data", "device") == data_kind(model)
            and not entry["detail"].startswith("not needed")  # stored up to version 0.1.1
        )
    }


class Checks:
    """Each check returns a short detail when the milestone is reached, or None.

    `shared` says that other projects use the environment too, so that only objects of this
    project's record count.
    """

    def __init__(self, env, model, record, shared=False):
        self.env, self.record, self.shared = env, record, shared
        self.model = keep_names(model, record)
        self.spare = not_needed(self.model)
        self.live = live_templates(env, record)
        self.capabilities = env.detect(self.live)
        self.actions, _ = desired_actions(env, self.model, self.live, record, self.capabilities)

    def _done(self, kinds, targets_views):
        """No open action of these kinds for views (or for templates)."""
        chosen = [a for a in self.actions if ("/" in a["target"]) == targets_views]
        return bool(chosen) and not any(a["kind"] in kinds for a in chosen)

    def m1(self):
        return f"BioT {self.capabilities['biotVersion']}"

    def m2(self):
        if self._done(("create_template", "add_attributes", "create_rule", "conflict"), False):
            return f"{len(our_templates(self.record))} templates"

    def m3(self):
        path = "/organization/v1/organizations"
        created = [o["id"] for o in self.record["objects"] if o["kind"] == "organization"]
        if any(id_ and self.env.try_get(f"{path}/{id_}")[0] == 200 for id_ in created):
            return "the organization of this project"
        if not self.shared:
            total = self.env.count(path, {"_id": {"notIn": [MANUFACTURER]}})
            return f"{total} organizations" if total else None

    def _of_our_templates(self, path, entity_type, **filters):
        """Up to SAMPLE entities of this model's templates of one type."""
        planned = {
            item["name"] for item in m.translate(self.model) if item["entityType"] == entity_type
        }
        ids = [t["id"] for t in self.live if t["name"] in planned and is_ours(self.record, t)]
        if not ids:
            return []
        filters["_templateId"] = {"in": ids}
        return self.env.search(path, filter=filters, limit=SAMPLE)["data"]

    @cached_property
    def devices(self):
        return self._of_our_templates("/device/v2/devices", "device")

    @cached_property
    def sessions(self):
        path = "/device/v1/devices/usage-sessions"
        return self._of_our_templates(path, "usage-session", _state={"eq": "DONE"})

    def _record_of(self, entities):
        """One stored record of these kinds, or None."""
        version = self.capabilities["genericEntities"]
        planned = {m.template_name(self.model, entity) for entity in entities}
        for template in self.live:
            if version and template["name"] in planned and is_ours(self.record, template):
                _, path, filters = records_paths(version, template)
                try:
                    found = self.env.search(path, filter=filters, limit=1)["data"]
                except ApiError as error:
                    if error.status != 403:
                        raise
                    continue  # the manufacturer may be refused what an organization stores
                if found:
                    return f"{template['displayName']}: {found[0].get('_name') or found[0]['_id']}"
        return None

    def _run_done(self):
        """A finished virtual run that stored a result. Its records were read back when made."""
        results = {entity["key"] for entity in _results(self.model)}
        for item in self.record["objects"]:
            if item["kind"] != "virtual-run" or item["state"] != "verified":
                continue
            if results & set(item["readBack"]):
                return f"the virtual run of {item['name'].split(' ')[1]}"
        return None

    def m4(self):
        if not m.has_device(self.model):
            return self._record_of(_shared_records(self.model))
        if self.devices:
            return f"device {self.devices[0]['_id']}"

    def m5(self):
        for device in self.devices:
            status = device.get("_status") or {}
            if any(not k.startswith("_") and value is not None for k, value in status.items()):
                return f"status of device {device['_id']}"

    def m6(self):
        if not m.has_device(self.model):
            return self._run_done() or self._record_of(_results(self.model))
        if self.sessions:
            return f"session {self.sessions[0]['_id']}"

    def m7(self):
        member_names = m.names(self.model)
        names = [
            member_names[entity["key"], attribute["key"]]
            for entity in self.model["entities"]
            for attribute in entity.get("attributes", [])
            if attribute.get("role") == "measurement"
        ]
        end = datetime.now(timezone.utc)
        window = {
            "from": (end - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "to": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for session in self.sessions:
            patient = (session.get("_patient") or {}).get("id")
            if not patient:
                continue
            filters = {
                "_patient.id": {"eq": patient},
                "_session.id": {"eq": session["_id"]},
                "timestamp": window,
                "attributes": {"in": names},
            }
            path = "/measurement/v2/measurements/raw"
            if self.env.search(path, filter=filters, limitPerPage=1)["data"]:
                return f"measurements in session {session['_id']}"

    def m8(self):
        if self._done(("configure_view", "manual_view"), True):
            return "the views of the plan are set"

    def run(self):
        """Milestone -> detail, for every milestone that a check can see today."""
        reached = {}
        for number in range(1, 9):
            detail = self.spare.get(f"M{number}") or getattr(self, f"m{number}")()
            if detail:
                reached[f"M{number}"] = detail
        return reached


def next_milestone(done, listed):
    """The first one that is still open, of the list that `milestones` gives."""
    return next((i for i in listed if i["needed"] and i["id"] not in done), None)
