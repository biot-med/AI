# Wearable monitor with a phone gateway

Use this shape when a patient wears a sensor, a phone app carries its data to BioT, and clinicians review each monitoring period.

| Part | What it holds |
|---|---|
| Wearable Sensor | The sensor and its phone app: status, limits and sampling |
| Monitoring Session | One wearing period with a short summary |
| Vital Sign Alert | A crossed limit, an empty battery or a sensor that is not worn |
| Clinician Review | The conclusion of a clinician about one session |
| Patient | Heart rate, SpO2 and skin temperature over time |
| Clinician | A role: treats patients and works with their data |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- The phone app is part of the sensor here, with its version as a status field. Make the gateway its own device type when one gateway serves several sensors.
- Measurements belong to the patient. BioT defines them on the Patient template, so `apply` adds them there only when you ask for it with `--patient-template`.
- The review comment is free text about a patient, so it is marked as protected health information.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
