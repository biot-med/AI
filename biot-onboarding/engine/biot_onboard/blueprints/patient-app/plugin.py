"""Patients who stopped using the app: raises an alert for a patient with an active care plan and no
session of the app for several days.

A sample. Validate it as part of your product before you use it for patients.
"""

from datetime import timedelta

import biot as connection
from names import FIELDS

QUIET_DAYS = 3
PATIENT = FIELDS["care_plan.planned_patient"]


def work(biot, event):
    if not event.scheduled:
        return "not a scheduled call"
    active = biot.find("care_plan", {FIELDS["care_plan.plan_state"]: {"eq": "active"}})
    starts = {}
    for plan in active:
        patient = connection.value_at(plan, f"{PATIENT}.id")
        # BioT leaves out the start when this plugin may not see personal data.
        start_date = plan.get(FIELDS["care_plan.start_date"])
        first = connection.moment(start_date or plan.get("_creationTime"))
        if patient and first:
            starts[patient] = min(first, starts.get(patient, first))
    failed = 0
    for patient, start in starts.items():
        try:
            check(biot, patient, start)
        except RuntimeError as error:  # one patient must not stop the others
            biot.log(f"patient {patient}: {error}")
            failed += 1
    if failed:
        raise RuntimeError(f"{failed} of {len(starts)} patients could not be checked")
    return f"patients checked: {len(starts)}"


def last_use(biot, patient, start):
    """The start of the last completed session. Looks at a few days first, because most patients
    were active then."""
    now = connection.now()
    for since in (now - timedelta(days=QUIET_DAYS), now - timedelta(days=30), start):
        done = {
            "_patient.id": {"eq": patient},
            "_state": {"eq": "DONE"},
            "_startTime": {"from": connection.iso(since)},
        }
        found = [connection.moment(one["_startTime"]) for one in biot.find("app_session", done)]
        if found:
            return max(found)
    return None


def check(biot, patient, start):
    used = last_use(biot, patient, start)
    since = used or start
    days = (connection.now() - since).days
    if days < QUIET_DAYS:
        return
    # One alert for each quiet time, also when a person has cleared it.
    for alert in biot.find("inactivity_alert", {"_patient.id": {"eq": patient}}):
        raised_at = connection.moment(alert.get("_setDateTime"))
        if alert.get("_state") != "CLEARED" or (raised_at and raised_at > since):
            return
    body = {
        "_name": "No use of the app",
        "_state": "ACTIVE",
        "_severity": "MINOR",
        FIELDS["inactivity_alert.days_inactive"]: days,
    }
    if used:
        body[FIELDS["inactivity_alert.last_used_on"]] = connection.iso(used)[:10]
    biot.create("inactivity_alert", body, under=patient)


def handler(event, context=None):
    return connection.run(work, event)
