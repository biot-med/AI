# Plugin deployment REST API

All requests go to the environment's API base URL: `https://api.<env>.biot-med.com`. Auth is a bearer JWT of an admin user (Manufacturer Admin). Versioned endpoint docs: `https://docs.biot-med.com/v<version>/docs/custom-lambda-deployment`.

## Getting a token (safely)

`BIOT_API_URL`, `BIOT_DEVELOPER_USER` and `BIOT_DEVELOPER_PASS` come from `~/.biot/.env` (see the repo-root `.env.example`). Load it once per shell:

```bash
set -a; . ~/.biot/.env; set +a
```

```bash
# Credentials live only in ~/.biot/.env — never in scripts, chats, or git.
JWT_TOKEN=$(curl -s -X POST "$BIOT_API_URL/ums/v2/users/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"$BIOT_DEVELOPER_USER\",\"password\":\"$BIOT_DEVELOPER_PASS\"}" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['accessJwt']['token'])")
```

Tokens are short-lived; re-login rather than storing tokens. For CI, prefer a dedicated admin account with a rotated password.

## Create a plugin

`POST /settings/v2/plugins` — multipart form:

| Field | Type | Content |
|---|---|---|
| `code` | file | The packed zip (`plugin.zip` for the Python seed, `packed/packed.zip` for Node). Omit for `deploymentPackageType: IMAGE`. |
| `config` | text | The stringified config JSON (see `plugin-config-schema.md`). |

```bash
curl -X POST "$BIOT_API_URL/settings/v2/plugins" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F "code=@/absolute/path/to/plugin.zip" \
  -F 'config={
    "name": "my_plugin",
    "displayName": "My Plugin",
    "version": 1,
    "runtime": "python3.12",
    "subscriptions": {
      "notifications": [
        { "entityTypeName": "usage-session", "actionName": "_update" }
      ]
    }
  }'
```

A 200/201 response means the plugin is **registered** (it includes the plugin's endpoint URL and an AWS console link). It does not prove the plugin fires — verify by triggering the subscription and reading the logs.

At first upload the platform auto-provisions the plugin's Service User and stamps `BIOT_SERVICE_USER_ID`, `BIOT_SERVICE_USER_SECRET_KEY`, `BIOT_BASE_URL` onto the Lambda. Don't send these in `environmentVariables`.

## Update a plugin

`PATCH /settings/v2/plugins/{name}` — same multipart shape as create, but **partial**: send only the fields you are actually changing. Fields you omit keep their current values; `name` comes from the URL and never needs to be in the body. `code` is optional too — omit it for config-only updates.

Always bump `version` (integer, one per upload) — it is what makes the platform pick up the change.

```bash
# New code only — re-packed zip, nothing else changed:
curl -X PATCH "$BIOT_API_URL/settings/v2/plugins/my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F "code=@/absolute/path/to/plugin.zip" \
  -F 'config={ "version": 2 }'

# One env var changed, no re-zip:
curl -X PATCH "$BIOT_API_URL/settings/v2/plugins/my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F 'config={ "version": 3, "environmentVariables": { "SCORE_THRESHOLD": "70" } }'

# Bigger timeout, no re-zip:
curl -X PATCH "$BIOT_API_URL/settings/v2/plugins/my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F 'config={ "version": 4, "timeout": 60 }'
```

**Send the minimum.** Re-sending unchanged fields is how config drifts: a stale `runtime` or a half-remembered `subscriptions` array silently overwrites what is deployed. Every field you include is a field you are asserting.

**Object-valued fields are replaced, not merged.** `environmentVariables` and `subscriptions` are swapped wholesale for what you send — so to add one variable to an existing set, send the **complete** new set, not just the new key. Read the current config first (`GET /settings/v2/plugins/{name}`) when you are not sure what is deployed.

Updating subscriptions is done exactly this way — there is no separate subscription endpoint for plugins; the platform's dispatcher re-registers the routing from the uploaded config.

> **If `PATCH` is rejected** (405 / 404 on an older environment), that version only implements `PUT` on this path — and `PUT` is a full replacement, so it needs the *complete* config object, not the partial one above. Check `https://docs.biot-med.com/v<BIOT_VERSION>/docs/custom-lambda-deployment` for your version.

## Delete a plugin

```bash
curl -X DELETE "$BIOT_API_URL/settings/v2/plugins/Plugin-my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN"
```

Note the `Plugin-` prefix on delete (the platform's internal resource name). Deleting drops the Lambda, its logs pointer, and its Service User. Prefer disabling (`enabledState: DISABLED`, or Console row menu → Disable) unless the plugin is truly gone.

## Postman collection outline

One collection, three requests, two collection variables (`BIOT_API_URL`, `JWT_TOKEN`):

1. **Upload plugin** — POST `{{BIOT_API_URL}}/settings/v2/plugins`, bearer `{{JWT_TOKEN}}`, formdata: `code` (file) + `config` (text).
2. **Update plugin** — PATCH `{{BIOT_API_URL}}/settings/v2/plugins/<name>`, formdata: `config` (text) with only the changed fields + a bumped `version`; add `code` (file) only when the zip changed — disable that row for config-only runs.
3. **Delete plugin** — DELETE `{{BIOT_API_URL}}/settings/v2/plugins/Plugin-<name>`.

Before each run: set the `code` file path (absolute), paste the config JSON (full object for the POST, changed fields only for the PATCH), refresh `JWT_TOKEN`.
