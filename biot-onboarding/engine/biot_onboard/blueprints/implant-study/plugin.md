# Sample plugin: age band without the age

Keeps the Age Band of a patient in step with the Age at Consent, so that analysts never need the exact age.

| Item | Value |
|---|---|
| Hook | NOTIFICATION, patient created and patient updated |
| Runtime | Python 3.12, standard library only |
| Reads | The Age at Consent of the patient |
| Writes | The Age Band of the same patient |

Steps:

1. Return at once when the patient has no Age at Consent.
2. Work out the band: under 40, 40 to 64, or 65 and over.
3. Return when the patient has this band already. Without this step the plugin's own update starts it again, without end.
4. Update the Age Band only.
5. Log the entity id, never the age or the name.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
