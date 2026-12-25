# Ready-made plugin: stop results after a failed control

Marks an analyzer that failed its quality control, so that nobody trusts results from it by accident.

| Item | Value |
|---|---|
| Runs | After a Quality Control Event is created |
| Code | Python 3.12, standard library only |
| Reads | The Quality Control Events and the preliminary Test Results of the same analyzer |
| Writes | One Analyzer Alert, and the flag Invalid on the preliminary results around the failed control |

What it does:

1. Return unless the event is about a Quality Control Event that did not pass.
2. Create one Analyzer Alert with the cause Control Failed, unless there is one that is open or was raised after this control.
3. Find the last control of this analyzer that passed before, and the first one that passed after.
4. Set the flag of the preliminary Test Results between the two to Invalid. A result without a time is marked too.
5. Never change a final result. A person has to correct it.

A control fails when its field Passed says no, so the plugin also fits tests that answer positive or negative. In a data model without results that it can mark, it stops after step 2.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
