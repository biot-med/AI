"""Missed treatments: compares each active prescription with the treatments of the last full week,
and raises an alert when the patient fell behind.

A sample. Validate it as part of your product before you use it for patients.
"""

from datetime import timedelta

import biot as connection
from names import FIELDS

PATIENT = FIELDS["prescription.prescribed_patient"]


def work(biot, event):
    if not event.scheduled:
        return "not a scheduled call"
    today = connection.now().replace(hour=0, minute=0, second=0, microsecond=0)
    end = today - timedelta(days=today.weekday())  # Monday of this week, in UTC
    start = end - timedelta(days=7)
    active = biot.find("prescription", {FIELDS["prescription.state"]: {"eq": "active"}})
    wanted = {}
    for prescription in active:
        patient = connection.value_at(prescription, f"{PATIENT}.id")
        # BioT leaves out the start when this plugin may not see personal data.
        start_date = prescription.get(FIELDS["prescription.start_date"])
        first = connection.moment(start_date or prescription.get("_creationTime"))
        number = prescription.get(FIELDS["prescription.treatments_per_week"])
        # A prescription that began during that week had no full week yet.
        if patient and number and first and first <= start:
            wanted[patient] = wanted.get(patient, 0) + number
    failed = 0
    for patient, number in wanted.items():
        try:
            check(biot, patient, number, start, end)
        except RuntimeError as error:  # one patient must not stop the others
            biot.log(f"patient {patient}: {error}")
            failed += 1
    if failed:
        raise RuntimeError(f"{failed} of {len(wanted)} patients could not be checked")
    return f"patients checked: {len(wanted)}"


def check(biot, patient, number, start, end):
    done = {
        "_patient.id": {"eq": patient},
        "_state": {"eq": "DONE"},
        "_startTime": {
            "from": connection.iso(start),
            "to": connection.iso(end - timedelta(seconds=1)),
        },
    }
    missed = number - len(biot.find("treatment", done))
    if missed <= 0:
        return
    week = connection.iso(start)[:10]
    for alert in biot.find("missed_treatment", {"_patient.id": {"eq": patient}}):
        raised_at = connection.moment(alert.get("_setDateTime"))
        same = alert.get(FIELDS["missed_treatment.week_start"]) == week
        if same or (raised_at and raised_at >= end):
            return  # that week has its alert, open or cleared
    body = {
        "_name": "Missed treatments",
        "_state": "ACTIVE",
        "_severity": "MINOR",
        FIELDS["missed_treatment.missed_count"]: missed,
        FIELDS["missed_treatment.week_start"]: week,
    }
    biot.create("missed_treatment", body, under=patient)


def handler(event, context=None):
    return connection.run(work, event)
