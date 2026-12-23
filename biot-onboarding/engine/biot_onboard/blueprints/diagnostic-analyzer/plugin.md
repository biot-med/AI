# Sample plugin: stop results after a failed control

Marks an analyzer that failed its quality control, so that nobody trusts results from it by accident.

| Item | Value |
|---|---|
| Hook | NOTIFICATION, generic entity created, limited to the Quality Control Event template |
| Runtime | Python 3.12, standard library only |
| Reads | The Quality Control Event, and the preliminary Test Results of the same analyzer |
| Writes | One Analyzer Alert, and the flag Invalid on the preliminary results since the last passed control |

Steps:

1. Return at once unless the message is about a Quality Control Event that did not pass.
2. Search for an active Analyzer Alert of this analyzer with the cause Control Failed. Create one when there is none.
3. Find the last control of this analyzer that passed.
4. Search the preliminary Test Results of this analyzer since that time, page by page.
5. Set their flag to Invalid. Never change a final result. A person has to correct it.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
