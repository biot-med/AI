---
description: Open the onboarding as a graphical wizard in the browser, from the login to first data
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" status*)
---

Open the graphical wizard. It walks through the same steps as the commands, and it uses the same project folder, so the user can change between the two at any time.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" wizard` in the project folder, in the background. It opens the user's browser and keeps running.
2. Say in at most three sentences: the wizard is open in the browser, it runs on this computer only, and nothing changes in BioT before the user confirms it on the page. If no browser opened, give the address that the command printed. The address holds a key, so the user keeps it to themself.
3. Then wait. "Your project" at the top of the page saves the work to a file, loads it, or starts again. Do not run `apply`, `organization`, `simulate`, `load` or `remove` while the wizard is open. Do not click in the wizard or call its address yourself: the confirmations on the page belong to the user.
4. When the user has a question about a step, answer it here. When they come back, run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" status` and say what comes next.

The wizard ends with "Close wizard" on its page, or by itself about two hours after the page was closed. Everything is saved in the project folder.
