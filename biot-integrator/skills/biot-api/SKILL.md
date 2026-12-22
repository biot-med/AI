---
name: biot-api
description: >
  Use this skill when the user asks about integrating any client application with
  the BioT medical device cloud backend via REST API. Trigger phrases include:
  "integrate with BioT", "connect to BioT", "call the BioT API", "BioT
  authentication", "BioT REST", "how do I fetch patients from BioT", "BioT
  token", "BioT API error", "BioT endpoint", "wire up BioT", or any question
  about BioT entities (patients, devices, caregivers, organizations,
  observations, usage sessions). Covers JavaScript/TypeScript and Python.
version: 0.1.0
---

# BioT API Integration

BioT is a cloud platform for medical device manufacturers. It provides a
Northbound REST API that client applications — web portals, desktop tools,
mobile apps, and backend services — use to manage patients, caregivers,
devices, observations, and organizations.

All API calls go to `https://<BIOT_API_BASE_URL>` over HTTPS. The base URL
is tenant-specific and is found in the BioT platform under **Settings → API**.

---

## Core Concepts

**Tenants and Organizations**: BioT is multi-tenant. Each manufacturer has a
tenant. Within a tenant, Organizations represent hospitals or clinics.

**Templates**: Patients, devices, and caregivers have custom fields defined by
the manufacturer's template. Custom fields are namespaced: if your template ID
is `cardiac_monitor`, a custom field appears as `cardiac_monitor_heartRate`.
Always confirm exact field names from your BioT template configuration.

**ABAC (Attribute-Based Access Control)**: BioT enforces fine-grained
permissions. A 403 response means the authenticated user lacks access to that
resource — this is expected behavior, not a bug.

**Pagination**: All list endpoints return `{ data: [...], metadata: { page,
pageSize, count } }`. Use `?page=1&pageSize=25` query params to paginate.

---

## Authentication Flow

Authentication uses the UMS (User Management Service). The flow is:

1. **Login** → `POST /ums/v2/users/login` with `{ username, password }`
2. Receive `accessJwt.token` (short-lived JWT) and `refreshJwt.token`; each
   object also carries `expiration` (an ISO 8601 date-time string)
3. Include `Authorization: Bearer <accessJwt.token>` on all subsequent requests
4. **Refresh** → `POST /ums/v2/users/token/refresh` with
   `{ "refreshToken": <refreshJwt.token> }` before `accessJwt.expiration`.
   The response has the same shape as login, so store both new tokens.
5. **Logout** → `POST /ums/v2/users/logout` to invalidate tokens

Always implement auto-refresh so the user is never interrupted by a 401.
On a 401 response: refresh the token, then retry the original request once.

See `references/auth-patterns.md` for complete implementations in
JavaScript/TypeScript and Python.

---

## Key Entity Groups

| Group | Base path | Entities |
|---|---|---|
| UMS | `/ums/v2/` | Users, auth, OTP |
| Organization | `/organization/v1/` | Patients, caregivers, organizations, files, alerts |
| Device | `/device/v2/` (CRUD) `/device/v1/` (sessions, firmware) | Devices, usage sessions, measurements, firmware |

See `references/api-reference.md` for the full endpoint catalogue.

---

## Common Integration Patterns

### Authenticated API Client

Wrap all HTTP calls through a single authenticated client that:
- Attaches `Authorization: Bearer <token>` automatically
- Handles 401 by refreshing and retrying once
- Raises clear errors on 4xx/5xx

### Service Layer

Create one service module per BioT domain (patients, devices, etc.) with one
function per operation. Keep HTTP logic in the auth client; keep BioT logic in
the service layer.

### Integration Testing — Always Run a Live Query

Whenever you help the user fetch or query a specific BioT entity, **always run a live test** to verify the query is working correctly before considering the task done. The test should:

1. Authenticate against the configured BioT API endpoint
2. Execute the exact query or fetch the entity the user asked for
3. Print or display the response (or the first result) to confirm the data is reachable and the field names are correct
4. If the query fails, diagnose the error (use the error-handling table above) and suggest a fix

This applies to any request that involves fetching data — listing entities, getting by ID, filtering, searching — not just code generation. Do not skip the live test even when the code looks correct; attribute names and template-specific fields must be confirmed against the real API response.

### Error Handling

| Status | Meaning | Action |
|---|---|---|
| 401 | Token expired | Refresh token, retry once |
| 403 | ABAC permission denied | Surface to user — not a code error |
| 404 | Entity not found | Handle gracefully |
| 422 | Validation error | Check body against template schema |
| 429 | Rate limited | Exponential backoff |
| 5xx | BioT service error | Log + surface to user |

### Configuration

Always externalise the API base URL. Never hardcode credentials. Use
environment variables or a config file the user can fill in.

```
BIOT_API_BASE_URL=https://api.<env>.biot-med.com
```

---

## Security Checklist

- HTTPS only — BioT rejects plain HTTP
- Store tokens in memory (never in `localStorage` for regulated medical contexts)
- Never hardcode usernames or passwords in source code
- CORS: BioT may require CORS configuration on your tenant for local development

---

## References

- **`references/api-reference.md`** — Full endpoint catalogue with request/response shapes
- **`references/auth-patterns.md`** — Complete auth implementations in JS/TS and Python
- **`references/service-patterns.md`** — Service layer patterns for patients, devices, and observations
- **`references/postman-examples.md`** — Real working API examples from BioT's Postman collection (all entity groups, search/filter patterns, file upload flows, generic entities, sessions & measurements)
- **General platform overview & integration guidelines**: https://docs.biot-med.com/docs/general ← start here for platform concepts, architecture, and onboarding guidance
- **Interactive REST API reference (authoritative)**: https://docs.biot-med.com/reference/getting-started ← full endpoint catalogue, request/response schemas, and live try-it-out
- BioT REST API guide: https://docs.biot-med.com/docs/biot-rest-api
- Common flow samples: https://docs.biot-med.com/docs/api-common-flows-samples
- Postman collection: https://www.postman.com/biot-team/biot-examples/overview

> **When in doubt**, direct users to the official docs above. The interactive API reference is the authoritative source for all endpoint schemas, field names, and request/response formats. The general overview page is the best starting point for anyone new to BioT's architecture and integration patterns.
