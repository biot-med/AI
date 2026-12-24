"""Age band without the age: keeps the age band of a patient in step with the age at consent, so
that analysts never need the exact age.

A sample. Validate it as part of your study before you use it for patients.
"""

import biot as connection
from names import FIELDS

AGE, BAND = FIELDS["patient.age_at_consent"], FIELDS["patient.age_band"]


def work(biot, event):
    if not event.about("patient", "create", "update"):
        return "not about a patient"
    patient = biot.read("patient", event.id)
    age = (patient or {}).get(AGE)
    if age is None:
        return f"patient {event.id}: no age, or this plugin may not see it"
    band = "under_40" if age < 40 else "age_40_to_64" if age < 65 else "age_65_and_over"
    # Without this the plugin's own change starts it again, without end.
    if patient.get(BAND) == band:
        return f"patient {event.id}: the band is right"
    biot.change("patient", event.id, {BAND: band})
    return f"patient {event.id}: band set"


def handler(event, context=None):
    return connection.run(work, event)
