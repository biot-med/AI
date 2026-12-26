# Troubleshooting

Read the engine's message to the user first. It usually names the fix.

| Message or symptom | What to do |
|---|---|
| `there is no env file` | Create it as `/biot-onboarding:connect` describes, or give its place with `--env-file` |
| `other users can read` the env file | The user runs the `chmod 600` command of the message |
| Sign-in answers 401 | The user checks the login in the BioT Console. Do not try more than twice: after about ten sign-ins BioT refuses an address for some minutes |
| An answer 403 | The login may not do this. A manufacturer login cannot create patients. An organization administrator can |
| An answer 504, or `no clear answer` | The change may have landed. Run the same command again. The engine looks for the change before it sends it again. A change that lands much later can still end up there twice. The virtual device reports that when it sees it |
| `is not finished` from the virtual device | An earlier run stopped halfway. Run `simulate` without a scenario, show the dry run, and finish that session first |
| `needs a real value`, or `BioT would refuse these values` | The virtual device cannot make up a value for a field of the model, and it has sent nothing. Make the field optional in the profile, or leave first data to the real device |
| `the profile changed since the plan was made` | Run `plan` again and show the user the new plan |
| `CONFLICT` in the plan | A template or an attribute with this name exists and is not from this project. Choose another prefix, or ask the owner of the environment |
| `this project's record belongs to` another address | Each environment needs its own project folder. To take the work along, use `save` here and `load` there. Do not copy `.biot/onboarding/` |
| `This is in the way` when starting again | Nothing was deleted. Something that this project did not create hangs on its objects. The message names it. The user settles it in the BioT Console, then looks again |
| `BioT refused to delete` | The run stopped there. Look again: the list shows what is left, and goes on from there |
| The message asks for `--confirm-permanent` | Show the user the list of permanent choices, and ask |
| The virtual device needs MQTT | Run the install command of the message. It writes only to `~/.biot/python` |
| A step for the portal says `by hand` | The environment has no Portal Builder API. The user follows the printed steps in the BioT Console and then confirms M8 |
| A portal view says `changed by hand since this project set it` | The user changed that view in the Portal Builder. The engine leaves it alone. If the plan prints steps for it, the user decides whether to follow them |
| `is not active` for an access rule, or a rule `by hand` in the plan | BioT did not take the rule, or somebody changed it. The role can change data now. Run `plan` and give the user its steps for the BioT Console, under Access Control. If that page is missing, BioT support turns it on |
| A role can still change data right after `apply` | A new access rule needs a few minutes until it works everywhere. Wait, then try again |
| `A deleted template had this name` | BioT keeps the Analytics DB table name of a deleted template. The engine used the next name. Queries that the user wrote need the new name |
| No Analytics DB | It is an add-on. The user asks their BioT contact. The rest works without it |

Do not work around a refusal with a direct API call. When the message does not help, collect the output of the command and the BioT version, and let the user ask BioT support. The output holds no password. Check it for names of organizations before it is shared.
