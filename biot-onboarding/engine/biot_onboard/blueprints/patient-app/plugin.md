# Ready-made plugin: patients who stopped using the app

Looks for patients with an active Care Plan and no App Session for three days, and raises an Inactivity Alert.

| Item | Value |
|---|---|
| Runs | Every day at 05:00 UTC |
| Code | Python 3.12, standard library only |
| Reads | Active Care Plans, and the completed App Sessions of each patient |
| Writes | One Inactivity Alert per patient and quiet time |

What it does:

1. Search the Care Plans with the state Active.
2. For each patient, find the last completed App Session. Without one, count from the start date of the plan.
3. Go to the next patient when the last use is less than three days ago.
4. Go on when an Inactivity Alert of this patient is open, or was raised since the last use.
5. Create the alert with the number of days and the date of the last use.

The number of days is `QUIET_DAYS` in `index.py`.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
