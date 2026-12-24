# BioT Claude Skills & Plugins

Claude Code skills and plugins for working with the **BioT Cloud** medical device
platform. Each folder is one skill: a set of instructions and reference docs that
Claude loads on demand to carry out a BioT task — developing and deploying
plugins, calling the REST API, reading service logs, and so on. Nothing here runs
on its own; the skills are what Claude follows when you ask it to do the work.

## Skills

- [biot-plugin-developer](biot-plugin-developer/) — develop, deploy, update, and
  troubleshoot BioT plugins (AWS Lambdas hosted and invoked by the platform).

## Plugins

- [biot-integrator](biot-integrator/) — integrate any client app with the BioT
  REST API: auth module, service layers, endpoint lookup, live calls, and error
  diagnosis. Commands: `/biot-integrator:auth`, `configure`, `debug`,
  `endpoint-run`, `endpoint-sample`, `integrate`, `service`.
- [biot-onboarding](biot-onboarding/) — self-paced onboarding: describe your
  device, patient app or algorithm, get a data model, apply it to your
  environment, send artificial first data and add plugins. Start with
  `/biot-onboarding:wizard` in the browser, or `/biot-onboarding:start` in the chat.

Plugins install through the repo's marketplace manifest
([.claude-plugin/marketplace.json](.claude-plugin/marketplace.json)). In Claude
Code:

```
/plugin marketplace add biot-med/AI
/plugin install biot-integrator@biot-med-ai
```

## Installation (skills)

Skills are installed by placing a skill folder — the one holding `SKILL.md` —
where Claude Code looks for it. There are two locations:

| Location | Scope |
|---|---|
| `~/.claude/skills/<skill>/` (`%USERPROFILE%\.claude\skills\<skill>\` on Windows) | Personal — available in every project you work on |
| `<your-project>/.claude/skills/<skill>/` | Project — committed alongside code, so your whole team gets it |

Clone this repo first, then pick **link** or **copy** for each skill you want.

### Option A — link (recommended)

A link means one copy on disk: `git pull` in the repo instantly updates the
installed skill, and you never reinstall. Use this if you keep the repo around.

```powershell
# Windows (PowerShell) — a junction needs no admin rights
New-Item -ItemType Junction `
  -Path "$env:USERPROFILE\.claude\skills\biot-plugin-developer" `
  -Target "C:\path\to\repo\biot-plugin-developer"
```

```bash
# macOS / Linux
ln -s /path/to/repo/biot-plugin-developer ~/.claude/skills/biot-plugin-developer
```

Remove a link with `Remove-Item`/`rm` on the link itself — that deletes only the
link, never the repo folder.

### Option B — copy

A copy is independent of the repo: nothing changes until you copy again. Use this
if you'd rather pin a known-good version, or won't keep the clone.

```powershell
# Windows (PowerShell)
Copy-Item -Recurse "C:\path\to\repo\biot-plugin-developer" `
  "$env:USERPROFILE\.claude\skills\"
```

```bash
# macOS / Linux
cp -r /path/to/repo/biot-plugin-developer ~/.claude/skills/
```

Copy the **whole folder**, including `references/` — the skill reads those files
at runtime, and a lone `SKILL.md` will fail partway through a task.

### Verify

Start a new Claude Code session (or restart the current one) and run `/skills` —
the skill should be listed by name. It loads on demand, so simply describing the
task ("deploy my BioT plugin") triggers it; `/biot-plugin-developer` invokes it
explicitly.

Then set up the shared configuration below — the skills need it before they can
reach your BioT environment.

## Configuration — the `.env` file

Every skill in this repo reads its parameters from **one** file in your user home
directory, so an environment is configured once rather than per skill. Skills
never hold credentials or URLs themselves; they load this file and use whatever
it defines.

| OS | Location |
|---|---|
| macOS / Linux | `~/.biot/.env` |
| Windows | `%USERPROFILE%\.biot\.env` (the same path as `~/.biot/.env` in Git Bash or WSL) |

Create it by copying the template at the repo root:

```bash
# macOS / Linux / Git Bash
mkdir -p ~/.biot && cp .env.example ~/.biot/.env && chmod 600 ~/.biot/.env
```

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force "$env:USERPROFILE\.biot"
Copy-Item .env.example "$env:USERPROFILE\.biot\.env"
```

Then fill in your values and load it into any shell that runs skill commands:

```bash
set -a; . ~/.biot/.env; set +a
```

The [.env.example](.env.example) header carries the PowerShell equivalent of that
load step, and documents each parameter inline.

### What belongs in it

| Variable | Purpose |
|---|---|
| `BIOT_API_URL` | API base URL of the target environment, `https://api.<env>.biot-med.com`. Deployments are per-environment, so keep one `.env` per environment (or switch this value) rather than mixing dev and prod. |
| `BIOT_VERSION` | The environment's BioT version (Console footer). Skills use it to pin docs links to the matching version, since API shapes change between releases. |
| `BIOT_DEVELOPER_USER` | Login of a Developer **or** Manufacturer Admin user — either role can deploy and configure plugins. |
| `BIOT_DEVELOPER_PASS` | That user's password. Used only to mint a short-lived JWT at `POST $BIOT_API_URL/ums/v2/users/login`. |

`~/.biot/.env` lives outside the repo by design and holds real credentials:
never commit a filled-in copy, and keep it readable only by you (`chmod 600`).
