# App for patients

Use this shape when patients use your app and there is no hardware. BioT stores sessions and measurements only for a device, so each installation of the app is one.

| Part | What it holds |
|---|---|
| App Installation | The app on one phone, with the settings that change remotely |
| App Session | One use of the app: the activity, the minutes and whether it was finished |
| Inactivity Alert | An alert about a patient who stopped using the app |
| Care Plan | How often a patient is to use the app |
| Questionnaire Answer | One filled-in questionnaire with its score |
| Patient | Movement rate and effort over time |
| Clinician | A role: treats patients and works with their data |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- In the portals, an App Installation is listed as a device. Its name is yours to choose.
- The app version is an ordinary field that the app updates, not a status message. A status message needs MQTT and a certificate on the phone.
- Decide how the app signs in: as the installation, with its own certificate, or as the user of the app. The review with BioT settles it.
- A new phone is a new installation. The sessions and the readings belong to the patient, so they stay together.
- Free text, dates and answers are about one patient, so they are marked as protected health information.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
