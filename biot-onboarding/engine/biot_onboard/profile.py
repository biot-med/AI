"""Solution profile: schema, validation and complexity flags (OB-21)."""

import json
from pathlib import Path

from biot_onboard import blueprint
from biot_onboard.schema import check


def load(path):
    return check("solution-profile", json.loads(Path(path).read_text(encoding="utf-8")))


def _shared_entities(profile):
    """More than two device types that use the same records."""
    devices = {device["key"] for device in profile.get("devices", [])}
    if len(devices) <= 2:
        return False
    for record in profile.get("records", []):
        targets = {reference["to"] for reference in record.get("references", [])}
        if len(devices & targets) > 1 or "device" in targets:
            return True
    return False


def complexity_flags(profile):
    """Reasons to offer the guided onboarding (OB-21). Empty for the self-paced path."""
    plans, people = profile.get("plans", {}), profile.get("people", {})
    weeks = plans.get("weeksToSubmission")
    checks = [
        (profile.get("integrations"), "an EHR or other system integration at launch"),
        (_shared_entities(profile), "more than two device types with shared entities"),
        (people.get("restrictedPersonas"), "a restricted persona that needs a deny rule"),
        (plans.get("dataMigration"), "data migration"),
        (
            plans.get("highAvailability") or len(plans.get("regions", [])) > 1,
            "high availability or more than one region",
        ),
        (weeks is not None and weeks <= 8, "a regulatory submission within eight weeks"),
    ]
    return [reason for flag, reason in checks if flag]


def explicit(profile):
    """The profile with every list written out, so that a form can change one item of it.

    It fits to the same model as before.
    """
    entities = blueprint.fit(blueprint.load(profile["blueprint"]), profile)["entities"]

    def items(kind, of=None):
        found = [e for e in entities if e["kind"] == kind and (of is None or e.get("of") == of)]
        dropped = {"kind"} | ({"of"} if of is not None else set())
        return [{k: v for k, v in entity.items() if k not in dropped} for entity in found]

    connections = {d["key"]: d.get("connection") for d in profile.get("devices", [])}
    devices = []
    for device in items("device"):
        if connections.get(device["key"]):
            device["connection"] = connections[device["key"]]
        device["commands"] = items("command", device["key"])
        device["alerts"] = items("device-alert", device["key"])
        devices.append(device)
    people = {
        **profile.get("people", {}),
        "organizationUsers": items("organization-user"),
        "caregivers": items("caregiver"),
    }
    result = {
        **profile,
        "complete": True,
        "devices": devices,
        "sessions": items("session"),
        "records": items("record"),
        "people": people,
    }
    patient = next((e for e in entities if e["kind"] == "patient"), None)
    if patient:
        fields = patient.get("attributes", [])
        people["patients"] = True
        people["patientFields"] = [a for a in fields if a.get("role") != "measurement"]
        if "references" in patient:
            people["patientReferences"] = patient["references"]
        result["measurements"] = [a for a in fields if a.get("role") == "measurement"]
        result["patientAlerts"] = items("patient-alert")
    else:
        people["patients"] = False
    return check("solution-profile", result)
