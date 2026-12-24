# Home therapy device

Use this shape when a patient treats themself at home on a schedule that a clinician sets, and the care team follows the actual use.

| Part | What it holds |
|---|---|
| Therapy Device | The device, its state and the settings that change remotely |
| Treatment | One treatment: the prescribed and the actual minutes, the intensity and who ended it |
| Self Test | A command that asks the device to test itself |
| Device Fault | A fault that needs a charge, a restart or a new device |
| Missed Treatments | An alert about a patient who fell behind the prescription |
| Prescription | How often, how long and how strong, per patient |
| Patient | Treatment intensity and skin contact over time |
| Clinician | A role: treats patients and works with their data |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- The prescription is a record of its own, so its history stays. The settings on the device are what the device uses. Copy a new prescription to the settings with a plugin, or let the clinician do both.
- Each treatment keeps the prescribed minutes of that day. A later change of the prescription does not rewrite the past.
- The dates and the instructions of a prescription are about one patient, so they are marked as protected health information.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
