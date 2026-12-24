# Ready-made plugin: count down the consumables

Lowers the uses left of the handpiece after each treatment, and raises a Service Alert when it is used up.

| Item | Value |
|---|---|
| Runs | After a Treatment changes |
| Code | Python 3.12, standard library only |
| Reads | The Treatment, the handpiece fitted last to the same system, and its treatments since then |
| Writes | The uses left of one Consumable, and one Service Alert when it reaches zero |

What it does:

1. Return unless the event is about a Treatment that is done.
2. Search the Consumables of this system with the part type Handpiece, and take the one that was fitted last. It needs a value for Uses When New and for Fitted At.
3. Count the completed treatments of this system since that time.
4. Set the uses left to the number when new, less the treatments. It is counted again each time, so an event that arrives twice or not at all does no harm.
5. At zero, create a Service Alert with the cause Consumable Empty, unless this handpiece has one already.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
