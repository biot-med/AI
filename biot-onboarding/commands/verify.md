---
description: Check which onboarding milestones are reached. Changes nothing
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" verify*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" confirm*)
---

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" verify`. It only reads.
2. Say which milestones are new and what the next action is. A milestone that is "not needed" has no meaning for this product, so do not mention it.
3. The engine cannot see M9 to M12. When the user says that one of them is done, ask what they saw, then run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" confirm M9 --note "<what they saw>"` with the right number. Never confirm a milestone that the user did not confirm.
