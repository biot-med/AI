# Diagnostic analyzer

Use this shape when one analyzer tests samples of many patients. The results belong to the patients. The analyzer belongs to nobody.

| Part | What it holds |
|---|---|
| Test Definition | One kind of test with its unit and reference values, shared by all organizations |
| Analyzer | One analyzer: its state, its reagents and its control settings |
| Analysis Run | One run with one or more samples |
| Analyzer Alert | A blocked analyzer, or one that needs attention |
| Test Result | One result of one patient, with the run and the analyzer it came from |
| Quality Control Event | One control measurement and whether it passed |
| Patient | The medical record number |
| Lab Technician | A role: runs the tests and works with their results |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- A result is a record, not a measurement. BioT stores measurements for a patient in a session, and one run holds samples of many patients.
- Test Definitions are global: the manufacturer maintains them, and every organization reads the same ones. That choice is permanent.
- The sample number and the time of a result can identify a person, so both are marked as protected health information.
- When a laboratory system sends the orders, that is an integration at launch. Say so in the interview.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
