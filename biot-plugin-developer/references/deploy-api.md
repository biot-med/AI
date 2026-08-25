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

`PUT /settings/v2/plugins/{name}` — same multipart shape. `code` is **optional**: omit it for config-only updates.

```bash
# Code + config update (bump "version"):
curl -X PUT "$BIOT_API_URL/settings/v2/plugins/my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F "code=@/absolute/path/to/plugin.zip" \
  -F 'config={ "name": "my_plugin", "displayName": "My Plugin", "version": 2, "runtime": "python3.12", "subscriptions": { "notifications": [ { "entityTypeName": "usage-session", "actionName": "_update" } ] } }'

# Config-only update (e.g. new env var), no re-zip:
curl -X PUT "$BIOT_API_URL/settings/v2/plugins/my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -F 'config={ "name": "my_plugin", "displayName": "My Plugin", "version": 3, "runtime": "python3.12", "environmentVariables": { "SCORE_THRESHOLD": "70" }, "subscriptions": { "notifications": [ { "entityTypeName": "usage-session", "actionName": "_update" } ] } }'
```

Send the **complete** config each time — treat it as a replacement, not a patch. Keep the canonical config JSON as a file in the plugin repo so every upload sends the same reviewed object. (Some deployments also accept `PATCH` on this path; `PUT` is the documented method — check your version's docs.)

Updating subscriptions is done exactly this way — there is no separate subscription endpoint for plugins; the platform's dispatcher re-registers the routing from the uploaded config.

## Delete a plugin

```bash
curl -X DELETE "$BIOT_API_URL/settings/v2/plugins/Plugin-my_plugin" \
  -H "Authorization: Bearer $JWT_TOKEN"
```

Note the `Plugin-` prefix on delete (the platform's internal resource name). Deleting drops the Lambda, its logs pointer, and its Service User. Prefer disabling (`enabledState: DISABLED`, or Console row menu → Disable) unless the plugin is truly gone.

## Postman collection outline

One collection, three requests, two collection variables (`BIOT_API_URL`, `JWT_TOKEN`):

1. **Upload plugin** — POST `{{BIOT_API_URL}}/settings/v2/plugins`, bearer `{{JWT_TOKEN}}`, formdata: `code` (file) + `config` (text).
2. **Update plugin** — PUT `{{BIOT_API_URL}}/settings/v2/plugins/<name>`, same body; make `code` optional by disabling the row for config-only runs.
3. **Delete plugin** — DELETE `{{BIOT_API_URL}}/settings/v2/plugins/Plugin-<name>`.

Before each run: set the `code` file path (absolute), paste the current config JSON, refresh `JWT_TOKEN`.
