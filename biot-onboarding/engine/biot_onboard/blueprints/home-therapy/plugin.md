# Ready-made plugin: missed treatments

Compares each active Prescription with the treatments of the last full week, and raises a Missed Treatments alert when the patient fell behind.

| Item | Value |
|---|---|
| Runs | Every day at 05:00 UTC |
| Code | Python 3.12, standard library only |
| Reads | Active Prescriptions, and the completed Treatments of the last full week, from Monday to Sunday in UTC |
| Writes | One Missed Treatments alert per patient and week |

What it does:

1. Search the Prescriptions with the state Active. One that began during that week or later has no full week yet, so it is left out.
2. For each patient, count the completed Treatments of that week.
3. Go to the next patient when the count reaches the prescribed number.
4. Go on when this patient has an alert for this week, open or cleared.
5. Create the alert with the number of missed treatments and the week start.

Change the hour in the schedule when your patients live in another time zone.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
