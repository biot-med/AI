# Ready-made plugin: age band without the age

Keeps the Age Band of a patient in step with the Age at Consent, so that analysts never need the exact age.

| Item | Value |
|---|---|
| Runs | After a patient is created or changes |
| Code | Python 3.12, standard library only |
| Reads | The Age at Consent of the patient |
| Writes | The Age Band of the same patient |

What it does:

1. Return when the patient has no Age at Consent.
2. Work out the band: under 40, 40 to 64, or 65 and over.
3. Return when the patient has this band already. Without this step the plugin's own change starts it again, without end.
4. Change the Age Band only.
5. Log the id of the patient, never the age or the name.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
