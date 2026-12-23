# Sample plugin: count down the consumables

Lowers the uses left of the handpiece after each treatment, and raises a Service Alert when it is empty.

| Item | Value |
|---|---|
| Hook | NOTIFICATION, usage session updated, limited to the Treatment template |
| Runtime | Python 3.12, standard library only |
| Reads | The Treatment, and the handpiece of the same system |
| Writes | The uses left of one Consumable, and one Service Alert when it reaches zero |

Steps:

1. Return at once unless the message is about a Treatment that is done. Notifications arrive for every matching entity in the environment.
2. Read the treatment again, and return when it was counted before. A notification can arrive twice.
3. Search the Consumables of this system with the part type Handpiece.
4. Lower the uses left by one, and never below zero.
5. At zero, search for an active Service Alert with the cause Consumable Empty. Create one when there is none.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
