"""Vital sign alert: raises an alert when a measurement crosses the limit set on the sensor.

A sample. Validate it as part of your product before you use it for patients.
"""

from datetime import timedelta

import biot as connection
from names import FIELDS

# (measurement, limit on the sensor, reason of the alert, whether a high value is the bad one)
CHECKS = (
    ("patient.heart_rate", "sensor.heart_rate_high", "high_heart_rate", True),
    ("patient.spo2", "sensor.spo2_low", "low_spo2", False),
)


def work(biot, event):
    if not event.about("patient", "saveMeasurement", "saveMeasurementBulk"):
        return "not about a measurement"
    sources = {}
    for device, patient, time in event.measured():
        sources.setdefault((device, patient), []).append(time)
    failed = 0
    for (device, patient), times in sources.items():
        try:
            look(biot, device, patient, min(times), max(times))
        except RuntimeError as error:  # one device must not stop the others
            biot.log(f"device {device}: {error}")
            failed += 1
    if failed:
        raise RuntimeError(f"{failed} of {len(sources)} devices could not be looked at in full")
    return f"devices looked at: {len(sources)}"


def look(biot, device, patient, start, end):
    sensor = biot.read("sensor", device)
    if not sensor:
        return
    limits = sensor.get("_configuration") or {}
    fields = [FIELDS[measured] for measured, *_ in CHECKS]
    rows = biot.measurements(patient, start, end + timedelta(seconds=1), fields)
    for measured, limit, reason, high in CHECKS:
        allowed = limits.get(FIELDS[limit])
        values = [
            row[FIELDS[measured]]
            for row in rows
            if row.get("sourceEntityId") == device and row.get(FIELDS[measured]) is not None
        ]
        if allowed is None or not values:
            continue
        worst = max(values) if high else min(values)
        if (worst > allowed) if high else (worst < allowed):
            alert(biot, device, reason, worst)


def alert(biot, device, reason, value):
    known = {"_device.id": {"eq": device}, FIELDS["vital_alert.reason"]: {"eq": reason}}
    body = {
        "_name": reason.replace("_", " ").capitalize(),
        "_severity": "MAJOR",
        FIELDS["vital_alert.reason"]: reason,
        FIELDS["vital_alert.measured_value"]: value,
    }
    connection.raise_alert(biot, "vital_alert", known, body, under=device)


def handler(event, context=None):
    return connection.run(work, event)
