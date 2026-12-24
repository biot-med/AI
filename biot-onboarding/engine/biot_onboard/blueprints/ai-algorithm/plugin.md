# Ready-made plugin: hand a new analysis to the algorithm

Starts the algorithm when an Analysis is created, and stores what it finds. Everything around the algorithm is ready. Your algorithm goes into the function `analyze` in `algorithm.py`.

| Item | Value |
|---|---|
| Runs | After an Analysis is created |
| Code | Python 3.12, standard library only |
| Reads | The Analysis, its input file and its Algorithm Version |
| Writes | One Analysis Result, and the state of the Analysis |

What it does:

1. Return unless the event is about an Analysis with the state Waiting.
2. Search for an Analysis Result of this Analysis. When there is one, only set the state to Done: an earlier call stopped before that step.
3. Read the input file. When the algorithm cannot read it, set the input quality to Rejected and the state to Failed, with the reason.
4. Run the algorithm in the version that the Analysis names.
5. Create the Analysis Result with the finding and the confidence, then set the state to Done. A result that exists is never changed.

A plugin may run for 15 minutes, and its files may have 50 MB. For a larger algorithm, start it in your own cloud from `analyze` and let that service store the result.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
