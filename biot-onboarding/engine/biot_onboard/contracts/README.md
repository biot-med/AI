# Contracts

JSON Schemas of every document the engine reads or writes. `biot_onboard/schema.py` checks them.

| File | Document |
|---|---|
| `solution-profile.json` | The customer's answers |
| `blueprint.json` | A ready solution shape |
| `neutral-model.json` | The data model in customer terms |
| `plan.json` | Actions, findings and permanent choices of one plan |
| `deployment-record.json` | What was created, with ids and read-back results |
| `milestones.json` | Local state: detected capabilities and milestone times |
| `simulator-profile.json` | What the virtual device sends |
| `plugins.json` | The plugins of a project: name, purpose and when they run |
| `saved-project.json` | What a file with saved work says about itself |
| `ready-plugin.json` | The ready-made plugin of a blueprint, with artificial data to try it |
