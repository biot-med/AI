---
description: Describe your product in about 15 minutes and get a solution profile
argument-hint: "[what your product does]"
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" blueprints*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" model*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" lint*)
---

Interview the user about their product and write a solution profile. Read `${CLAUDE_PLUGIN_ROOT}/skills/biot-onboarding/references/interview.md` first and follow it. Read `${CLAUDE_PLUGIN_ROOT}/skills/biot-onboarding/references/profile.md` before you write the profile.

The user may have given a description already: $ARGUMENTS

1. When `.biot/onboarding/profile.json` exists, ask whether to change it or to start again. A change keeps every other answer.
2. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" blueprints` and go through the topics of `interview.md`, one topic at a time.
3. Write the profile to `profile.json` in the project folder.
4. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" lint --profile profile.json`. Fix a mistake of yours in the profile. Bring a finding that needs a decision to the user, in their words.
5. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" model` and show the user a short summary: the device types if there are any, the sessions, the measurements, the records, the people, and which fields are protected health information.
6. List what you assumed and what is still open. Ask for a clear confirmation. Change the profile and repeat steps 4 to 6 until the user confirms.
7. When lint says that a guided onboarding is a better fit, tell the user the reason and that BioT offers one. The user decides. The self-paced path stays open.
8. The next command is `/biot-onboarding:plan`.
