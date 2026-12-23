---
description: "Send first data from a virtual device: status, a session and measurements"
argument-hint: "[scenario]"
disable-model-invocation: true
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**)
---

Bring first data into the user's environment. This command writes synthetic data.

1. The data needs an organization and its administrator. Ask the user which one to use:
   - An organization that exists: `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" organization --adopt --name "<name>" --admin-email <address>` finds it and sends nothing.
   - A new one: run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" organization --name "<name>" --admin-email <address>` as a dry run. BioT sends an invitation email to that address, so name the address and ask for a yes before you add `--apply`. The user then opens the email and sets a password.
2. The virtual device signs in as that administrator too. Ask the user to add these two lines to their env file in their own editor. Never ask for the values:

   ```text
   ONB_ORG_ADMIN_USER=
   ONB_ORG_ADMIN_PASS=
   ```

3. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" simulate`. It is a dry run and lists what the virtual device will create.
4. Tell the user that measurements cannot be deleted later through the public API, and that the patient is artificial. Ask for a yes. Then run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" simulate --apply`.
5. When the command asks for MQTT, show the user the install command of the message and run it after their yes.
6. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" verify`, and tell the user where to look: the device, the patient and the session in the Organization Portal.
7. Offer a scenario of the blueprint, such as an alert case. It is a new session with new measurements, so it needs its own yes. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" simulate --scenario <name>` as a dry run first. A wrong name prints the available ones. Tell the user what it will write and that the measurements stay, and ask. After a yes, run the same command with `--apply`.
8. The next command is `/biot-onboarding:extend`.
