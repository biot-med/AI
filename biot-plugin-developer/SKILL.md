---
name: biot-plugin-developer
description: "Develop, deploy, and update plugins on a BioT environment: pack the Lambda zip, upload it via the BioT Console or the plugin REST API, set subscriptions (notifications, interceptions, cron), environment variables, runtime and resources, then verify the plugin fires and troubleshoot when it doesn't. Trigger whenever the user says 'develop a BioT plugin', 'deploy my plugin', 'upload a BioT plugin', 'update the plugin', 'change plugin subscriptions', 'plugin is not firing', 'configure plugin environment variables', 'enable/disable a plugin', 'delete a plugin', or describes pushing custom Lambda code to their BioT environment."
---

# BioT Plugin Developer

Deploy, configure, update, and verify BioT plugins (AWS Lambda functions managed by the BioT platform) on any BioT environment.

**Audience:** customer developers deploying their own plugins to their BioT environment. Every step is either an exact Console click path or a copy-pasteable command. No BioT-internal access is assumed — only an admin (Manufacturer Admin) login to the customer's own Console/API.

## What a plugin deployment consists of

Two artifacts, uploaded together or separately:

1. **Code** — a zip of the Lambda source (or a Docker image tag). Built with the seed's pack script.
2. **Config** — a JSON object: identity (`name`, `displayName`, `version`), runtime settings (`runtime`, `handler`, `timeout`, `memorySize`, `environmentVariables`), and **subscriptions** — what makes the platform invoke the Lambda (entity notifications, API interceptions, or a cron schedule).

The platform hosts the Lambda in BioT's AWS account, auto-provisions a **Service User** for it at first upload, and stamps `BIOT_SERVICE_USER_ID`, `BIOT_SERVICE_USER_SECRET_KEY`, and `BIOT_BASE_URL` onto the deployed function — the plugin uses these to call back into the BioT REST API. You do not create these credentials yourself.

Full config field reference: `references/plugin-config-schema.md`.

## Workflow

### 1. Gather the inputs

**All parameters come from `~/.biot/.env`** — the shared config file for every BioT skill. Read it first (`cat ~/.biot/.env`) and load it before running any command:

```bash
set -a; . ~/.biot/.env; set +a
```

If the file doesn't exist, copy the repo-root `.env.example` (shared by all BioT skills) to `~/.biot/.env` and fill it in. It holds only environment-wide values (`BIOT_API_URL`, `BIOT_VERSION`, `BIOT_DEVELOPER_USER`, `BIOT_DEVELOPER_PASS`) — **plugin-specific values are never stored there**; ask the user for them each time (use AskUserQuestion, in one pass, for whatever is still unknown):

1. **Environment** (`BIOT_API_URL`) — the API base URL (`https://api.<env>.biot-med.com`). The Console for the same environment is `https://console.<env>.biot-med.com`. Deployments are per-environment; dev and prod are separate uploads.
2. **BioT version** (`BIOT_VERSION`) of that environment (Console footer, or ask the admin). Pin all docs links to it: `https://docs.biot-med.com/v<version>/...` — API shapes change between versions.
3. **Plugin repo location** and language (Python or Node — determines the pack command and `runtime`).
4. **Hook type and subscriptions** — what should invoke the plugin. See the subscriptions section of `references/plugin-config-schema.md`.
5. **New plugin or update?** — updates keep the plugin `name` and go to a different endpoint.
6. **Plugin-specific environment variables** — anything beyond the auto-set Service User trio. Never use the `BIOT_` prefix for custom variables.

### 2. Pack the code

From the plugin repo root, using the seed's own pack script — never hand-roll the zip:

- **Python**: `python scripts/pack.py` → `plugin.zip`. **Check `TARGET_PY` inside `scripts/pack.py` first** — it must equal the `runtime` you will put in the config (e.g. `TARGET_PY = "3.12"` ↔ `"runtime": "python3.12"`). The script downloads Linux wheels for that exact version; a mismatch produces import errors at cold start.
- **Node**: `npm run zip` → `packed/packed.zip`.

Verify the zip has `index.py` / `index.js` at its **root** (not nested inside a folder): `unzip -l plugin.zip | head`.

### 3. Deploy — Console path (recommended)

The Console is the primary path: it validates the form, shows current state, and avoids token handling.

1. Log in to the Console as an admin → **Settings → Plugins** (Plugin Configuration page).
2. **Add Plugin** (or click an existing row to edit). The form has three tabs:
   - **Basic Info**: name, display name, version, state, deployment type (ZIP or Docker image).
   - **Configuration**: runtime, handler (default `index.handler`), timeout, memory, ephemeral storage, Analytics DB access (read-only toggle), environment variables.
   - **Subscriptions**: notifications (Entity Type + Action + optional Template), interceptions (Type `PRE_REQUEST` / `POST_REQUEST` / `ADAPT_ENTITY` + API ID + optional Order), or a cron schedule for non-specific plugins.
3. Upload the zip, save.
4. The row's **⋮ menu** gives: Copy Endpoint, open AWS Console, **View Logs**, Disable, Delete.

### 4. Deploy — API path (for scripting / CI)

Exact request shapes, curl commands, and a ready Postman collection outline: `references/deploy-api.md`. Summary:

- **Create**: `POST /settings/v2/plugins` — multipart form, fields `code` (the zip) + `config` (stringified JSON).
- **Update**: `PATCH /settings/v2/plugins/{name}` — same multipart shape, but **partial**: send only the fields that changed (e.g. `{ "version": 2 }` plus the zip). `code` is optional too, so config-only changes (subscriptions, env vars, timeout) don't need a re-zip.
- **Delete**: `DELETE /settings/v2/plugins/{name}`.
- Auth: admin JWT as `Authorization: Bearer`. Keep the token in an environment variable; never paste tokens into chats, commits, or tickets.

**Always send `runtime` explicitly.** If it is missing, the platform silently defaults to a Node runtime — a Python zip then fails at cold start with `Runtime.ImportModuleError: Cannot find module 'index'`. This is the single most common deploy mistake.

**Keep the config minimal.** On create, send identity + `runtime` + `subscriptions`, and only override `timeout` / `memorySize` / `handler` / `enabledState` when the plugin actually needs a non-default. On update, send only the fields you are changing. Every extra field is drift on the next re-upload.

### 5. Verify it fires

Do not declare a deployment done until the plugin has demonstrably run once:

1. Trigger the subscribed event (create/update the subscribed entity, call the intercepted API, or wait one cron tick).
2. Console → Settings → Plugins → your plugin → ⋮ → **View Logs** (opens CloudWatch). Open the newest log stream; look for the seed's `got event` line, which shows only the event type and the entity ID (or your own first log line). If that line prints the whole event, the plugin was built from an older seed: change it to log only the event type and the entity ID, because the event contains the access token and may contain patient data.
3. Confirm the effect: the entity change, the modified response, or the side effect your `perform` code produces.
4. If nothing arrives in the logs within ~2 minutes, go to troubleshooting — a plugin that registers but never fires is almost always a subscriptions problem.

Logging from plugin code is just `print(...)` (Python) / `console.log(...)` (Node) — the platform routes stdout to CloudWatch. Never log the whole event, tokens, secrets or patient data; log the event type and entity IDs instead. For searching across many invocations use CloudWatch Logs Insights.

### 6. Update an existing plugin

1. Bump `version` in the config (integer, increment each upload) and keep `name` identical.
2. Code change → re-pack (step 2) → `PATCH` with `code` + a `config` of just `{ "version": <n> }`, or re-upload in the Console edit form.
3. Config-only change (subscriptions, env vars, timeout) → `PATCH` with `config` only, carrying the bumped `version` and the changed fields — nothing else.

**Send only what changed.** Omitted fields keep their deployed values; re-sending a stale `runtime` or a half-remembered `subscriptions` array is how config silently drifts. Note that object-valued fields (`environmentVariables`, `subscriptions`) are *replaced*, not merged — to add one env var, send the complete new set. `GET /settings/v2/plugins/{name}` shows what is currently deployed.
4. Re-verify (step 5). Changing subscriptions only takes effect through a re-upload/update — there is no separate subscriptions API for plugins.

## Troubleshooting

Work through `references/troubleshooting.md` — it is ordered by frequency. Headline items:

| Symptom | Most likely cause |
|---|---|
| `Runtime.ImportModuleError: Cannot find module 'index'` at cold start | `runtime` omitted from config (defaulted to Node) or zip has nested root folder |
| Python `ModuleNotFoundError` for a dependency | pack script's `TARGET_PY` ≠ config `runtime`, or deps not vendored into the zip |
| Plugin registered, `ENABLED`, but never invoked | wrong subscription shape for the hook type; or (after a platform upgrade) event wiring not recreated — re-upload the plugin to re-register |
| Plugin runs but gets `403 ACCESS_DENIED` calling BioT APIs | the auto-provisioned Service User lacks a permission — grant it via its role in the Console, then retry |
| Works locally, times out deployed | cold start + external call exceeds `timeout` — raise it (max 900s); for command flows also raise the command's `_timeoutInSeconds` |

## Rules

1. **Pin docs to the environment's version** — `https://docs.biot-med.com/v<version>/docs/plugin-configurations` and `/docs/custom-lambda-deployment`, never the unversioned URL.
2. **`runtime` is always explicit** in every create and update.
3. **One plugin `name` forever** — renaming means delete + create, which drops history and the Service User. Pick the name once.
4. **Secrets stay out of band** — tokens and Service User secrets live in env vars and the Console, never in chat, code, or version control.
5. **Verify by observed invocation**, not by a 200/201 on the upload. Registration success ≠ the plugin fires.
6. **Disable, don't delete, when debugging** — `enabledState: DISABLED` (or the row menu's Disable) preserves config and logs.

## Reference files

- `references/plugin-config-schema.md` — every config field with type, default, limits; all three subscription shapes; environment variable rules.
- `references/deploy-api.md` — create/update/delete requests with curl, auth, and a Postman collection outline.
- `references/troubleshooting.md` — failure catalog with root causes and fixes, from real deployments.

## When NOT to trigger

- Writing a new plugin from scratch → scaffold it first (seed repos: `biot-med/plugin-lambda-seed-python-public`, `biot-med/plugin-lambda-seed-public`); come back here to deploy.
- Frontend/portal work, dashboards, or data-model changes → different skills; nothing here touches templates or UIs.
- Hosting the Lambda in your own AWS account rather than inside BioT → that is an external-service integration: you create the Service User manually and subscribe via the dispatcher API (see the versioned docs page "Interception and Notification subscription"); only the auth pattern from this skill carries over.
