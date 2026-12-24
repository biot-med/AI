# Implant with an external programmer

Use this shape for a clinical study of an implant that clinicians read and set with an external programmer.

| Part | What it holds |
|---|---|
| Study Monitor | Study staff who work with subject codes |
| Clinical Study | The protocol, shared by all sites |
| Implant | The implant of one patient, with its battery and its settings |
| Programmer | The external unit a clinician uses |
| Follow-up Visit | One visit in which the implant is read and set |
| Implant Alert | A battery or a lead that needs attention |
| Study Subject | The link between a patient and the study, under a code |
| Implantation | Which implant a subject received, and when |
| Adverse Event | An event of one subject |
| Patient | Lead impedance and stimulation current over time, and the age |
| Investigator | A role: the physician who treats the subjects of one site |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- Each study site is an organization. A site sees only its own subjects.
- Names and dates stay on the patient or are marked as protected health information. Analysis uses the Subject Code and the Age Band.
- BioT allows access unless a rule denies it. The Study Monitor needs a deny rule for patients before the first real subject is enrolled. Name this role as a restricted persona in the interview, and the review covers it.
- A blinded study needs a deny rule for the Study Arm too.
- The virtual device sends its data as the implant. In your product the programmer signs in and sends the implant's data.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
