"""Milestone checks M1 to M12. Read-only. None pages through the device list."""

from datetime import datetime, timedelta, timezone
from functools import cached_property

from biot_onboard import model as m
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
MANUFACTURER = "00000000-0000-0000-0000-000000000000"
SAMPLE = 10
# These need the user's word today. M9 to M11 get their own checks with the parts that produce them.
CONFIRMED_BY_USER = ("M8", "M9", "M10", "M11", "M12")


class Checks:
    """Each check returns a short detail when the milestone is reached, or None.

    `shared` says that other projects use the environment too, so that only objects of this
    project's record count.
    """

    def __init__(self, env, model, record, shared=False):
        self.env, self.record, self.shared = env, record, shared
        self.model = keep_names(model, record)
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
        if self._done(("create_template", "add_attributes", "conflict"), False):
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

    def m4(self):
        if self.devices:
            return f"device {self.devices[0]['_id']}"

    def m5(self):
        for device in self.devices:
            status = device.get("_status") or {}
            if any(not k.startswith("_") and value is not None for k, value in status.items()):
                return f"status of device {device['_id']}"

    def m6(self):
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
        if not names:
            return "not needed, this model has no measurements"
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
            detail = getattr(self, f"m{number}")()
            if detail:
                reached[f"M{number}"] = detail
        return reached


def next_milestone(state):
    return next((name for name in TITLES if name not in state["milestones"]), None)
