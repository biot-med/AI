---
description: "Add a plugin: ready-made for the starting point, or your own. Try it, deploy it, see it work"
argument-hint: "[what the plugin should do]"
disable-model-invocation: true
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**)
---

Help the user to get a plugin into their environment. A plugin is the user's own code. BioT runs it when data changes, or at set times. The data model must be applied first.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin`. It lists the plugins of the project and the ready-made one, offline.
2. Ask which one the user wants:
   - **The ready-made one.** Say what it does and when it runs. Then run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin add`.
   - **Their own.** Ask for a name, one sentence about what it does, and when it runs. Then run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin add --name "<name>" --does "<sentence>"` with `--on <record>:created,changed,measured` or with `--every hour|day|week|month --at <HH:MM in UTC>`. For a week, add `--weekday MON`. The keys of the records are in the output of `model`.
3. For an own plugin, run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin prompt <key>` and do what it says. Change files only in the folder that it names. For the plugin of an algorithm, the user's algorithm goes into the function `analyze` in `algorithm.py`. Never invent a medical rule, a limit or an algorithm: ask the user for it.
4. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin try <key>`. It runs the plugin on this computer with artificial data, and nothing reaches BioT. Show what it would write, and ask whether this is right.
5. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin deploy <key>`. It is a dry run. Name the environment and the plugin, and say when it runs. Say that the user validates it as part of their product before they use it with real patients. Ask for a clear yes. Then run the same command with `--apply`.
6. See it work:
   - Ready-made: run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin test <key>` as a dry run. It lists the artificial data that it sends. After a yes, run it with `--apply`. It needs the organization and its administrator from `/biot-onboarding:simulate`.
   - Own: the user starts it with data of their own and looks at the result. Ask what they saw, then run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin seen <key> --note "<what they saw>"`. Never confirm what the user did not see.
7. To stop a plugin, run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin off <key>` as a dry run, and after a yes with `--apply`. `plugin on <key>` starts it again. Nothing is deleted.

When somebody changed or deleted the plugin in the BioT Console, `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plugin check <key>` says so. It only reads. For a changed plugin, the user either goes on with it in the Console, or puts the files of the project in its place with `plugin replace <key>`: first a dry run, then after a yes with `--apply`. Say that the code from the Console is then lost. A deleted plugin can be deployed again, or taken off the list with `plugin remove <key>`.

After a change of the code or of the data model, the list says so. Try the plugin again, then deploy it again.

A plugin that checks or stops API calls is not part of this. When it has an error, it can block every user of the environment. The user sets it up in the BioT Console together with their BioT contact.
