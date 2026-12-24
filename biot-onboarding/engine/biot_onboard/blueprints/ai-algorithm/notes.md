# AI algorithm

Use this shape when your product is software that analyses a file or data, and a person decides about the result. BioT stores no device for it.

| Part | What it holds |
|---|---|
| Algorithm Version | One version of the algorithm, shared by all organizations |
| Analysis | One input, the version that analyses it and how far it is |
| Analysis Result | What the algorithm found, and how sure it is |
| Clinician Review | What a clinician decided about the result |
| Patient | The person that an analysis is about |
| Clinician | A role: treats patients and works with their data |
| Support Engineer | A role at your company: looks at data and changes none |

Choices to check for your product:

- Every result leads to its analysis, and through it to the input and the algorithm version. Keep these links: they show later how a result came about.
- The clinician's decision is a record of its own. Nobody corrects the result of the algorithm.
- The input can identify a person, so the file is marked as protected health information. Take the file types that your algorithm reads.
- Algorithm Versions are global: you maintain them, and every organization reads the same ones. That choice is permanent.
- Decide where the algorithm runs: in your own cloud, which reads and writes over the API, or in a BioT plugin.
- BioT stores measurements over time only in a session of a device. An algorithm that needs them starts from another blueprint, and takes the records of this one.
- Option lists, types and uniqueness cannot change later. Read the list that `plan` prints before you confirm.
- The roles are a start. A role that only looks at data comes with one access rule. Set finer rules in the BioT Console, under Access Control.
