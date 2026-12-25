# Clinic equipment

Use this shape when trained staff treat with a system that stays in the clinic, and the manufacturer follows the fleet.

| Part | What it holds |
|---|---|
| Operator | A trained member of the clinic's staff |
| Treatment System | One system: its state, its counters and its service settings |
| Treatment | One treatment by an operator |
| Service Alert | A system that needs service or a new part |
| Consumable | A part that wears out, with the uses left |
| Service Event | An installation, a planned service, a repair or an update |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- BioT keeps every session under a patient, and refuses one without. When you do not want to register patients, create one patient without personal data for each clinic, and name it in every treatment. First data does the same with an artificial patient.
- The model holds no patient data. When you need it later, answer the interview's question about patients with yes and name the fields that you need.
- Free text is where patient names slip in. Work Done is marked as protected health information for that reason. Still tell service staff not to write names there.
- Each clinic is an organization. A distributor who looks after several clinics needs access rules of its own, so talk to BioT about it.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
