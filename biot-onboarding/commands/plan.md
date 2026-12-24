---
description: Compare your data model with your BioT environment. Changes nothing
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plan*)
---

Show the user what would change in their environment. This command only reads.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" plan`.
2. Explain the result in the user's words, in this order:
   - What will be created, and how many changes that takes.
   - The access rules. A role that only looks at data gets one rule, which refuses it every change. The other roles have what BioT allows by default, which is nearly every change. Say which role is which. When a line says `by hand`, read its reason and its steps to the user.
   - What is added to the Patient template. Every patient in the environment shares that template.
   - Conflicts and lint findings, with what to change in the profile.
   - Choices that cannot change later: names of tables, types, option lists, uniqueness and the scope of records. Show the list of the output. Do not shorten it to "some choices are permanent".
3. When the plan proposes to use an existing Patient attribute, ask the user whether it has the same meaning and the same unit. When it does, set `reuse` in the profile and plan again.
4. When something is wrong, change the profile through `/biot-onboarding:interview`, never by an API call.
5. When the user is content, the next command is `/biot-onboarding:apply`. The user types it.
