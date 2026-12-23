# Sample plugin: missed treatments

Compares each active Prescription with the treatments of the past week, and raises a Missed Treatments alert when the patient fell behind.

| Item | Value |
|---|---|
| Hook | SCHEDULED, once a day |
| Runtime | Python 3.12, standard library only |
| Reads | Active Prescriptions, and the completed Treatments of the last seven days |
| Writes | One Missed Treatments alert per patient and week |

Steps:

1. Search the Prescriptions with the state Active, page by page.
2. For each patient, count the completed Treatments of the last seven days.
3. Go to the next patient when the count reaches the prescribed number.
4. Search for an alert of this patient with the same week start. Go on when there is one.
5. Create the alert with the number of missed treatments and the week start.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
