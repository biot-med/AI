---
description: Write the solution document, the diagram of the data model, the review request and the promotion steps
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/skills/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" handover*)
---

Write the handover documents. This command is offline and sends nothing.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/engine/run.py" handover`.
2. Read `handover/review-request.md` and `handover/solution-document.md`. Help the user to answer the open questions. A question that they can answer now goes into the profile. Then run the command again. Finish every change of the profile before step 3, because each run writes the drafts again.
3. Improve the text of the solution document with the user where it is thin, above all the purpose, the users and the flows. Do not change names, types or the list of permanent choices: they come from the engine. Do not write that the product is compliant, cleared or approved. That status belongs to the manufacturer and its regulators.
4. An earlier version that the user edited is kept in `handover/previous`. Say so when the command replaced one.
5. Tell the user to read the drafts and to send the folder to their BioT contact themself, with a request for one review of 60 minutes or less. Never send it for them.
6. The promotion to staging and production follows `handover/promotion.md`. When it is prepared, confirm M12 with `/biot-onboarding:verify`.
