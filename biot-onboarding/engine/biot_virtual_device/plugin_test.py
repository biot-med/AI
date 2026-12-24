"""Starts a ready-made plugin with artificial data, and looks for what it should write.

Each recipe works on the virtual device and on artificial patients of this project only.
"""

from datetime import timedelta

from biot_onboard.env import BiotError, records_paths
from biot_onboard.record import find
from biot_virtual_device.device import DEVICES, PATIENTS, VirtualDevice, iso, mandatory_values

WAITS = (2, 5, 10, 15, 30, 60)
ATTEMPTS = 2  # a new subscription may need a few minutes
MINUTES = 2  # length of the artificial session
DEVICE_ALERTS = "/device/v1/devices/alerts"
PATIENT_ALERTS = "/organization/v1/users/patients/alerts"


class Recipe:
    """`start` sends what starts the plugin. `seen` says what the plugin wrote, or None."""

    def __init__(self, env, site, store, model, simulator, address=None, **options):
        self.env, self.site, self.address = env, site, address
        self.device = VirtualDevice(env, site, store, model, simulator, **options)
        self.say = self.device.say
        # The status needs MQTT, and no ready-made plugin looks at it.
        self.device.profile = {**self.device.profile, "status": [], "sessionMinutes": MINUTES}

    def name(self, entity, member):
        return self.device.names[entity, member]

    def ready(self):
        """The organization and the live templates. Stops when the data model is not there."""
        self.organization = self.device._organization()
        self.templates = self.device._templates()

    def session(self, scenario=None):
        self.device.run(scenario)

    def make_device(self):
        template = self.templates[self.device.profile["device"]]
        values = mandatory_values(template, self.device.device)
        self.device._device(self.organization, template, values)

    def make_patient(self):
        template = self.templates["patient"]
        values = mandatory_values(template, self.device.patient)
        return self.device._patient(self.organization, template, values)

    def make_record(self, key, name, values, ids):
        """A record of the test, with references to what is in `ids`."""
        entity = self.device.entities[key]
        links = self.device._references(entity, ids)
        body = {self.name(key, field): value for field, value in values.items()}
        body |= mandatory_values(self.templates[key], name, {*links, *body})
        body |= {member: {"id": ids[target]} for member, target in links.items()}
        self.device._record(entity, self.templates[key], {"_name": name, **body}, self.organization)

    def records(self, key, filters):
        version = self.env.generic_entities(self.device.live)
        path, search, wanted = records_paths(version, self.templates[key])
        return self.site.search(search, filter={**wanted, **filters}, limit=100)["data"]

    def device_alerts(self, key, field, value):
        """The alerts of the virtual device with this reason."""
        filters = {"_device.id": {"eq": self.device.device}}
        found = self.device._pages(self.env, DEVICE_ALERTS, filter=filters)
        return [alert for alert in found if alert.get(self.name(key, field)) == value]

    def clear(self, alerts):
        """An open alert of an earlier test would keep the plugin from raising a new one."""
        for alert in alerts:
            if alert.get("_state") != "ACTIVE":
                continue
            path = f"/device/v1/devices/{self.device.device}/alerts/{alert['_id']}"

            def cleared(answer, path=path):
                live = self.env.get(path)
                return live if live.get("_state") == "CLEARED" else None

            body = {"_state": "CLEARED", "_clearNotes": "Cleared for a new test"}
            self.env.write("PATCH", path, body, cleared)

    def run(self):
        """What the plugin wrote. Stops when it wrote nothing."""
        self.ready()
        for attempt in range(ATTEMPTS):
            self.start()
            self.say("waiting for the plugin")
            for wait in WAITS:
                found = self.seen()
                if found:
                    return found
                self.env.pause(wait)
            if attempt + 1 < ATTEMPTS:
                self.say("nothing yet. A new plugin may need a few minutes, so once more")
        raise BiotError(
            "the data arrived, but the plugin wrote nothing that can be seen. Run the test again "
            "in a few minutes. If that does not help, look at the plugin's log: BioT support gives "
            "access to it. Ask them too whether the plugin's own user may see personal data"
        )


class DeviceAlert(Recipe):
    """A session whose data must raise an alert on the virtual device."""

    alert = field = value = scenario = ""

    def ready(self):
        super().ready()
        self.make_device()
        found = self.device_alerts(self.alert, self.field, self.value)
        self.clear(found)
        self.before = {alert["_id"] for alert in found}

    def start(self):
        self.session(self.scenario)

    def seen(self):
        found = self.device_alerts(self.alert, self.field, self.value)
        if any(alert["_id"] not in self.before for alert in found):
            label = self.device.entities[self.alert]["label"]
            return f"it raised an alert on {self.device.device}: {label}"
        return None


class VitalSign(DeviceAlert):
    alert, field, value = "vital_alert", "reason", "high_heart_rate"
    scenario, limit = "high-heart-rate", 100
    about = [
        "sets the high limit of the heart rate on the virtual device to 100",
        "sends a short session with a heart rate above it",
        "looks for a new alert on the virtual device",
    ]

    def ready(self):
        super().ready()
        name, path = self.name("sensor", "heart_rate_high"), f"{DEVICES}/{self.device.device}"

        def there(answer=None):
            live = self.env.get(path)
            return live if (live.get("_configuration") or {}).get(name) == self.limit else None

        if not there():
            self.env.write("PATCH", path, {"_configuration": {name: self.limit}}, there)


class FailedControl(DeviceAlert):
    alert, field, value = "analyzer_alert", "cause", "control_failed"
    scenario = "control-failed"
    about = [
        "sends a short run with a quality control that did not pass",
        "looks for a new alert on the virtual analyzer",
    ]


class Consumables(Recipe):
    about = [
        "gives the handpiece of the virtual system 180 uses, if it has no number yet",
        "sends a short, completed treatment",
        "looks whether the handpiece has fewer uses left",
    ]
    new = 180

    def part(self):
        filters = {self.name("consumable", "used_in") + ".id": {"eq": self.device.device}}
        kind = self.name("consumable", "part_type")
        found = [p for p in self.records("consumable", filters) if p.get(kind) == "handpiece"]
        return found[0] if found else None

    def ready(self):
        super().ready()
        part, left = self.part(), self.name("consumable", "uses_left")
        self.before = self.new
        if not part:
            return  # the session brings one
        new, fitted = self.name("consumable", "uses_when_new"), self.name("consumable", "fitted_at")
        if part.get(new) is None or not part.get(fitted):
            path = f"/generic-entity/{self.env.generic_entities(self.device.live)}/generic-entities"
            if path.startswith("/generic-entity/v3"):
                path += f"/{self.templates['consumable']['name']}"
            start = iso(self.device.clock() - timedelta(minutes=MINUTES + 1))
            body = {new: self.new, fitted: start, left: self.new}
            self.site.write(
                "PATCH",
                f"{path}/{part['_id']}",
                body,
                lambda answer: next((p for p in [self.part()] if p.get(new) == self.new), None),
            )
        elif part.get(left) is not None:
            self.before = part[left]

    def start(self):
        self.session()

    def seen(self):
        part = self.part()
        left = (part or {}).get(self.name("consumable", "uses_left"))
        if left is not None and left < self.before:
            return f"it lowered the uses left from {self.before} to {left}"
        return None


class QuietPatient(Recipe):
    """A scheduled plugin. It is called once, for a patient without any session."""

    plan = alert = ""
    values = {}

    def ready(self):
        super().ready()
        prefix, number = self.device.model["naming"]["prefix"], 1
        while True:
            self.device.patient = f"{prefix}_quiet_patient_{number}"
            self.device.full_name = {"firstName": "Quiet", "lastName": f"Testpatient{number}"}
            entry = find(self.device.record, "patient", self.device.patient)
            if not entry or not entry["id"] or not self.alerts(entry["id"]):
                break
            number += 1  # that patient has its alert already, so it shows nothing new
        self.make_device()
        self.patient = self.make_patient()
        start = iso(self.device.clock() - timedelta(days=30))[:10]
        ids = {
            "organization": self.organization,
            "patient": self.patient,
            "device": self.device.device,
            self.device.profile["device"]: self.device.device,
        }
        values = {**self.values, "start_date": start}
        self.make_record(self.plan, f"plugin test {number}", values, ids)

    def alerts(self, patient):
        filters = {"_patient.id": {"eq": patient}}
        return list(self.device._pages(self.site, PATIENT_ALERTS, filter=filters))

    def start(self):
        status = self.env.call_plugin(self.address)
        if status in (0, 502, 503, 504):  # seen live right after a deployment
            self.say(
                f"the plugin gave no result yet ({status or 'no answer'}). That is usual when new"
            )
        elif status != 200:
            self.say(f"the plugin answered {status}")

    def seen(self):
        if self.alerts(self.patient):
            label = self.device.entities[self.alert]["label"]
            return f"it raised an alert for the artificial patient: {label}"
        return None


WHOLE_RUN = (
    "BioT then runs the whole plugin. It looks at every patient with an active plan, and "
    "raises each alert that is due, also for patients that are not artificial"
)


class MissedTreatments(QuietPatient):
    plan, alert = "prescription", "missed_treatment"
    values = {"state": "active", "treatments_per_week": 5}
    about = [
        "creates an artificial patient with a prescription that began 30 days ago",
        "calls the plugin without waiting for its time, and again if nothing appears",
        WHOLE_RUN,
        "looks for an alert of the artificial patient",
    ]


class InactivePatients(QuietPatient):
    plan, alert = "care_plan", "inactivity_alert"
    values = {"plan_state": "active"}
    about = [
        "creates an artificial patient with a care plan that began 30 days ago",
        *MissedTreatments.about[1:],
    ]


class AgeBand(Recipe):
    about = [
        "sets the age at consent of the virtual patient",
        "looks whether the age band follows",
    ]
    choices = ((52, "age_40_to_64"), (71, "age_65_and_over"))

    def ready(self):
        super().ready()
        self.path = f"{PATIENTS}/{self.make_patient()}"

    def band(self):
        return self.site.get(self.path).get(self.name("patient", "age_band"))

    def start(self):
        now, age = self.band(), self.name("patient", "age_at_consent")
        years, self.wanted = next(c for c in self.choices if c[1] != now)

        def there(answer):
            live = self.site.get(self.path)
            return live if live.get(age) == years else None

        self.site.write("PATCH", self.path, {age: years}, there)

    def seen(self):
        return "it set the age band of the virtual patient" if self.band() == self.wanted else None


class Algorithm(Recipe):
    about = [
        "stores an artificial analysis that waits, with an artificial image as its input file",
        "looks for its result. Your algorithm has to accept that image",
    ]

    def ready(self):
        profile, kept = self.device.profile, []
        for record in profile["records"]:
            if record["entity"] == "analysis":
                state = {"key": "analysis_state", "value": "waiting"}
                skipped = ("analysis_state", "completed_at", "input_quality")
                values = [s for s in record["values"] if s["key"] not in skipped]
                kept.append({**record, "values": [*values, state]})
            elif record["entity"] == "algorithm_version":
                kept.append(record)
        self.device.profile = {**profile, "records": kept}
        super().ready()
        self.before = {analysis["_id"] for analysis in self.records("analysis", {})}

    def start(self):
        self.session()

    def seen(self):
        state = self.name("analysis", "analysis_state")
        for analysis in self.records("analysis", {}):
            if analysis["_id"] in self.before:
                continue
            if analysis.get(state) == "done":
                return "it stored a result for the artificial analysis"
            if analysis.get(state) == "failed":
                reason = analysis.get(self.name("analysis", "failure_reason"))
                raise BiotError(
                    f"the plugin ran, but it marked the artificial analysis as failed: {reason}"
                )
        return None


RECIPES = {
    "vital_sign_alert": VitalSign,
    "count_consumables": Consumables,
    "failed_control": FailedControl,
    "missed_treatments": MissedTreatments,
    "inactive_patients": InactivePatients,
    "age_band": AgeBand,
    "run_algorithm": Algorithm,
}
