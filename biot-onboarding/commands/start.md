---
description: Start or continue the BioT onboarding. Shows where you are and what comes next
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" status*)
---

Guide the user through the BioT onboarding. Use the `biot-onboarding` skill for the rules.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" status` in the project folder.
2. When no milestone is reached, explain the path in at most eight lines: connect, describe the product (a device, a patient app or an algorithm), review the plan, apply it, send artificial first data, then extend and hand over. Say that nothing changes in the environment without an explicit yes, and that the path to first data usually fits in one sitting.
   Offer the choice once: `/biot-onboarding:wizard` opens the same steps as a graphical wizard in the browser, or the user goes on here with the commands.
3. When milestones are reached, say in one or two sentences what is done.
4. Name the one next command, from this table, and why.

| Next | Command |
|---|---|
| M1 is missing | `/biot-onboarding:connect` |
| There is no `.biot/onboarding/profile.json` | `/biot-onboarding:interview` |
| M2 or M8 is missing | `/biot-onboarding:plan`, then `/biot-onboarding:apply` |
| M3 to M7 is missing | `/biot-onboarding:simulate` |
| M9 or M10 is missing | `/biot-onboarding:extend` |
| M11 is missing | Connect the real device, app or algorithm. The artificial first data is the reference |
| M12 is missing | `/biot-onboarding:handover` |
