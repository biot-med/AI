---
description: Create the planned data model in your BioT environment, after your confirmation
disable-model-invocation: true
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**)
---

Create the planned data model. This command changes the user's environment, and some choices are permanent.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" apply` first. It is a dry run and sends nothing.
2. Name the environment's address, the number of changes, the templates and the access rules by name and the choices that cannot change later. Ask: "Shall I create this in <address>?" Wait for a clear yes to this question. A yes from earlier in the conversation is not enough.
3. After the yes, run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" apply --apply --confirm-permanent`.
4. When the output says that the Patient template still needs attributes, name them, say that every patient in this environment shares this template, and ask for a second yes. Then run the same command with `--patient-template` added.
5. When the command stops, read the message to the user and run the same command again only when the message says so. The engine reads back what exists and continues. It creates nothing twice.
6. When it set an access rule, say that BioT needs a few minutes until the rule works everywhere, and that the user should then try the role with a test user before real users come. When it says that a rule refuses changes to every user, tell the user at once: they turn it off in the BioT Console, under Access Control, or ask BioT support to do it.
7. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" verify`.
8. The next command is `/biot-onboarding:simulate`.
