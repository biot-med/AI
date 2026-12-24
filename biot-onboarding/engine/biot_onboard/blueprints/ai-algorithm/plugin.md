# Sample plugin: hand a new analysis to the algorithm

Starts the algorithm when an Analysis is created, and stores what it finds. The algorithm runs in the plugin when it is small, or in your own cloud, which the plugin then calls.

| Item | Value |
|---|---|
| Hook | NOTIFICATION, generic entity created, limited to the Analysis template |
| Runtime | Python 3.12, standard library only |
| Reads | The Analysis, its input file and its Algorithm Version |
| Writes | One Analysis Result, and the state of the Analysis |

Steps:

1. Return at once unless the message is about an Analysis with the state Waiting.
2. Search for an Analysis Result of this Analysis. When there is one, stop: the message came twice.
3. Ask BioT for a download link of the input file, and check that the algorithm can read it. When it cannot, set the input quality to Rejected and the state to Failed, with the reason.
4. Run the algorithm in the version that the Analysis names. When it takes longer than a plugin may run, start it in your own cloud and let that service do step 5.
5. Create the Analysis Result with the finding and the confidence, then set the state to Done. Never change a result that exists.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
