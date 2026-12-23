"""Solution profile: schema, validation and complexity flags (OB-21)."""

import json
from pathlib import Path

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
