# Plugin `config` JSON — full field reference

The `config` multipart field is one stringified JSON object. Schema as documented for BioT 2.4.x (`docs/custom-lambda-deployment` on your version's docs site is the authority — always cross-check against `https://docs.biot-med.com/v<version>/docs/custom-lambda-deployment`).

```json
{
  "name": "string",
  "displayName": "string",
  "version": 1,
  "runtime": "string",
  "handler": "string",
  "timeout": 30,
  "memorySize": 128,
  "ephemeralStorage": 512,
  "environmentVariables": { "KEY": "value" },
  "enabledState": "ENABLED",
  "analyticsDbAccess": false,
  "deploymentPackageType": "ZIP",
  "imageTag": "string",
  "cronSchedule": "string",
  "subscriptions": {
    "interceptionOrder": 2,
    "interceptions": [
      { "type": "PRE_REQUEST|POST_REQUEST|ADAPT_ENTITY", "apiId": "string", "entityTypeName": "string", "order": 5 }
    ],
    "notifications": [
      { "entityTypeName": "string", "actionName": "string", "templateName": "string" }
    ]
  }
}
```

## Field-by-field

The **Required** column applies to `POST` (create). On `PATCH` (update) the config is partial: send only the fields you are changing plus a bumped `version` — omitted fields keep their deployed values.

| Field | Required | Default | Notes |
|---|---|---|---|
| `name` | Yes | — | Unique identifier within the environment. The platform prefixes the underlying resources with `Plugin-` (relevant for CloudWatch log group names and DELETE). Choose once; renaming = delete + recreate. |
| `displayName` | Yes | — | Label shown in the Console. |
| `version` | Yes | — | Integer. Start at 1, increment on every upload — include it in every `PATCH`, it is what makes the platform pick up the change. |
| `runtime` | **Treat as required** | Node runtime (silent) | Lambda runtime id, e.g. `python3.12`, `python3.14`, `nodejs22.x`, `nodejs24.x`, `java21`. **If omitted, the platform silently defaults to Node** — a Python zip then fails at cold start. Always send it, matching the pack script's target version. |
| `handler` | No | `index.handler` | Entry point. The official seeds use the default — override only for non-seed code. |
| `timeout` | No | platform default (raised to 60s on 2.4.1+; older docs say 3s) | Seconds, max 900. Raise for slow external calls. |
| `memorySize` | No | 128 | MB. Raise for large payload processing. |
| `ephemeralStorage` | No | 512 | MB of `/tmp`. |
| `environmentVariables` | No | empty | Key-value map. **Do not use the `BIOT_` prefix for your own keys** — that namespace is reserved for the auto-set Service User variables (`BIOT_SERVICE_USER_ID`, `BIOT_SERVICE_USER_SECRET_KEY`, `BIOT_BASE_URL`), which you must not send yourself. |
| `enabledState` | No | `ENABLED` | `ENABLED` / `DISABLED`. Upload disabled when you want to register without going live. |
| `analyticsDbAccess` | No | false | Grants the plugin read-only access to the Analytics DB. |
| `deploymentPackageType` | No | `ZIP` | `ZIP` or `IMAGE`. For `IMAGE`, omit the `code` multipart field and set `imageTag`. |
| `imageTag` | Conditional | — | Required when `deploymentPackageType` is `IMAGE`. |
| `cronSchedule` | No | — | Cron expression; schedules a non-specific plugin. The only trigger mechanism that needs no `subscriptions`. |
| `subscriptions` | Conditional | — | Required for anything event- or interception-driven. Omit entirely for manually/cron-invoked plugins. |

## Subscriptions

### Notifications (entity events)

```json
"subscriptions": {
  "notifications": [
    { "entityTypeName": "usage-session", "actionName": "_update" },
    { "entityTypeName": "patient", "actionName": "_create" }
  ]
}
```

- `entityTypeName` — the entity type, e.g. `patient`, `device`, `usage-session`, `command`, `generic-entity`.
- `actionName` — the lifecycle action. Environments and versions vary in spelling (`_create`/`_update`/`_delete` vs `CREATE`/`UPDATE`); copy the exact value from your version's docs page or from an existing working plugin in the Console rather than guessing.
- `templateName` — optional narrow-down to one template (Generic Entities V3 environments).

### Interceptions (API request/response hooks)

```json
"subscriptions": {
  "interceptionOrder": 2,
  "interceptions": [
    { "type": "PRE_REQUEST",  "apiId": "POST/organization/v1/users/patients", "order": 5 },
    { "type": "POST_REQUEST", "apiId": "GET/device/v1/devices/{deviceId}" },
    { "type": "ADAPT_ENTITY", "entityTypeName": "patient" }
  ]
}
```

- `type` — `PRE_REQUEST` (before the API runs; can modify or **block** the request by returning a 4XX/5XX with a structured error body), `POST_REQUEST` (after success; can modify the response), `ADAPT_ENTITY` (post-variant that receives the affected entity).
- `apiId` — `METHOD/path` of the intercepted API, exactly as in the API reference. Required for `PRE_REQUEST` / `POST_REQUEST`.
- `entityTypeName` — required for `ADAPT_ENTITY` instead of `apiId`.
- `order` / `interceptionOrder` — execution priority when multiple plugins intercept the same API (integer > 1).

> **Older seed/config shape.** Pre-2.4.x material (including the official seeds' Postman examples) uses `"preInterceptors": [...]` / `"postInterceptors": [...]` instead of the unified `interceptions` array. If your environment rejects one shape, try the other — and prefer whatever `https://docs.biot-med.com/v<version>/docs/custom-lambda-deployment` shows for your exact version.

### Cron (non-specific plugins)

Set top-level `cronSchedule` (cron format). No `subscriptions` block. The plugin's `nonspecific` hook receives the invocation.

## Wrong-shape symptom table

| You configured | Actual hook type in code | Result |
|---|---|---|
| `notifications` | interceptor | Registers fine, never fires |
| `interceptions` | notification | Registers fine, never fires |
| nothing | notification/interceptor | Registers fine, never fires |
| `apiId` with wrong method or path casing | interceptor | Never fires — `apiId` must match the API reference exactly |

"Registers but never fires" is the signature of every one of these — which is why deployment ends with an observed invocation, not a 201.
