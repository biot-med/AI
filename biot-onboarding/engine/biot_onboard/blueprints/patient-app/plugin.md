# Sample plugin: patients who stopped using the app

Looks for patients with an active Care Plan and no App Session for several days, and raises an Inactivity Alert.

| Item | Value |
|---|---|
| Hook | SCHEDULED, once a day |
| Runtime | Python 3.12, standard library only |
| Reads | Active Care Plans, and the last completed App Session of each patient |
| Writes | One open Inactivity Alert per patient |

Steps:

1. Search the Care Plans with the state Active, page by page.
2. For each patient, search the last completed App Session. Without one, count from the start date of the plan.
3. Go to the next patient when the last use is less than three days ago.
4. Search for an open Inactivity Alert of this patient. Go on when there is one.
5. Create the alert with the number of days and the date of the last use.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
