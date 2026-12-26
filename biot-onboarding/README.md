# BioT Onboarding Plugin

From an empty BioT environment to a working data model and first data, at your own pace. You describe your product: a physical device, an app that patients use, or an algorithm that analyses data. The plugin proposes a data model with basic user roles, shows what it would change, applies it after your confirmation, and sends artificial first data.

## Commands

| Command | What it does |
|---|---|
| `/biot-onboarding:start` | Shows where you are and what comes next |
| `/biot-onboarding:wizard` | Opens all the steps as a graphical wizard in your browser |
| `/biot-onboarding:connect` | Checks the login, the BioT version and the add-ons |
| `/biot-onboarding:interview` | Asks about your product in about 15 minutes and writes a solution profile |
| `/biot-onboarding:plan` | Compares your data model with your environment. Changes nothing |
| `/biot-onboarding:apply` | Creates the data model after your confirmation |
| `/biot-onboarding:simulate` | Sends first data: status, a session and measurements of a virtual device, or the records of one artificial run |
| `/biot-onboarding:verify` | Checks the milestones. Changes nothing |
| `/biot-onboarding:plugin` | Adds a plugin, ready-made or your own, tries it on your computer, and deploys and tests it after your confirmation |
| `/biot-onboarding:extend` | Starter queries and starter questions |
| `/biot-onboarding:handover` | Solution document draft, diagram of the data model, review request, promotion steps, checklist |
| `/biot-onboarding:status` | The milestones and the next action |

## Install

In Claude Code:

```
/plugin marketplace add biot-med/AI
/plugin install biot-onboarding@biot-med-ai
```

You need:

- Python 3.10 or later.
- For the step "First data" with a device that sends status: the MQTT library, `python3 -m pip install paho-mqtt`. The wizard offers to install it.
- A development environment of BioT and a manufacturer admin login for it.
- `~/.biot/.env` with `BIOT_API_URL`, `BIOT_DEVELOPER_USER` and `BIOT_DEVELOPER_PASS`, readable only by you (`chmod 600`). The wizard writes this file for you.

Then open an empty folder for your project and run `/biot-onboarding:start`, or `/biot-onboarding:wizard` if you prefer a graphical interface. Both use the same project folder, so you can change between them.

New to BioT? Every step of the wizard explains its words in plain language, with links to the documentation and short videos.

## Without Claude Code

The engine works alone. The wizard is the easiest way to use it. Run this in your project folder, with the path to this plugin:

```bash
python3 engine/run.py wizard
```

Every other command that writes is a dry run without `--apply`.

```bash
python3 engine/run.py --help
```

Start from one of the blueprints in `engine/biot_onboard/blueprints/`, and write a profile as [profile.md](skills/biot-onboarding/references/profile.md) describes.

## What it does with your data

- The engine talks only to the BioT environment in your env file. It sends no usage data to anyone.
- The wizard is a page that this engine serves on your own computer. Other computers cannot open it, and it loads nothing from the internet. A link to the documentation or to a video on YouTube opens only when you choose it.
- Your conversation is handled by Claude under your own agreement with Anthropic. Do not put real patient data into it.
- Your password stays in the env file. The access token is kept in `~/.biot/onboarding-tokens.json`, which only you can read, until it expires. The next command uses it, so that BioT does not block you for too many sign-ins. You can delete the file at any time. The state in `.biot/onboarding/` holds no secret.
- The engine changes only what it created. It deletes only when you start again under "Your project" in the wizard: it shows the whole list, you type the number of objects, and it saves your work to a file first. If anybody else's data hangs on one of these objects, it deletes nothing and says what is in the way. In every other step it deletes nothing. One exception to "only what it created" is the Patient template: it adds attributes there, only with your explicit confirmation.
- A file with saved work holds no login. It can hold code of plugins, so load only files that you trust, and read the code before you try it.
- It sets one kind of access rule: a role that only looks at data is refused every change. You set all other rules in the BioT Console, and the engine does not change a rule after it has set it. Try each role with a test user before real users come.

## License

Use of this plugin is governed by the BioT Customer License in the root of this repository.
