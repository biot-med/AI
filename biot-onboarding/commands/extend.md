---
description: "Next steps after first data: a plugin, starter queries and portal views"
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" extend*)
---

Help the user with the first extension of their solution.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" extend`. It writes starter queries and starter questions with the names of this project to the `extend` folder. It deploys nothing.
2. Ask what the user wants first:
   - **A plugin.** Ask the user to type `/biot-onboarding:plugin`. It has a ready-made plugin for their starting point, and it prepares, tries and deploys one of their own. For a plugin in another language or with extra packages, use the `biot-plugin-developer` skill of BioT's public AI repository, github.com/biot-med/AI, and then `/biot-onboarding:verify` to confirm M9.
   - **A dashboard.** The queries in `extend/starter-queries.sql` run on the Analytics DB, which is an add-on. With AI Studio the user can ask the questions of `extend/starter-questions.md` instead. When a query has answered, confirm M10.
   - **Portal views.** The plan has set the first ones. Change them in the Portal Builder of the BioT Console.
3. For an application of their own, point to the `biot-integrator` plugin of the same repository.
