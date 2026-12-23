---
description: Check the BioT login, the version and the add-ons
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" connect*)
---

Connect this project to the user's BioT environment.

1. Ask the user whether `~/.biot/.env` exists. Never open, print or search that file yourself: it holds a password.
2. When it does not exist, give the user these commands to run, and let them fill in the file in their own editor:

   ```bash
   mkdir -p ~/.biot && touch ~/.biot/.env && chmod 600 ~/.biot/.env
   ```

   ```text
   BIOT_API_URL=
   BIOT_DEVELOPER_USER=
   BIOT_DEVELOPER_PASS=
   ```

   The API address is in the BioT Console under Technical Information. The user is a manufacturer admin or the developer user of the environment. Ask the user never to paste the password into the chat.
3. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" connect`. When the file is somewhere else, run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" --env-file <path> connect`, and use the same option with every later command.
4. Report the version and the add-ons in one or two sentences. When the Analytics DB is not active, say that dashboards and AI Studio need it and that the rest of the onboarding does not.
5. When sign-in fails, do not try again in a loop. BioT blocks an address for some minutes after about ten sign-ins. Ask the user to check the user name and the password in the BioT Console first.
6. The next command is `/biot-onboarding:interview`.
