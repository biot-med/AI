# BioT REST API Reference

Full endpoint catalogue for the BioT Northbound REST API.
All paths are relative to `https://<BIOT_API_BASE_URL>`.
All requests require `Authorization: Bearer <accessToken>` except login/refresh.
All request/response bodies are `application/json`.
All requests must use HTTPS.

> **Official documentation**
> - General platform overview & integration guidelines: https://docs.biot-med.com/docs/general
> - Interactive REST API reference (authoritative, with schemas & try-it-out): https://docs.biot-med.com/reference/getting-started
>
> Always refer to the live API reference above for the most up-to-date endpoint schemas, field names, and response structures.

---

## Authentication — UMS (User Management Service)

| Method | Path | Description |
|---|---|---|
| POST | `/ums/v2/users/login` | Login with username + password. Returns `accessJwt` and `refreshJwt`. |
| POST | `/ums/v2/users/token/refresh` | Exchange refresh token for a new access token. |
| POST | `/ums/v2/users/logout` | Invalidate current session tokens. |
| POST | `/ums/v2/users/otp/generate` | Generate OTP code (returns `requestId` + masked phone). |
| POST | `/ums/v2/users/otp/login` | Login using OTP code + requestId. |
| GET  | `/ums/v2/users/me` | Get current authenticated user profile. |
| PATCH | `/ums/v2/users/me` | Update current user profile. |

### Login Request Body
```json
{ "username": "user@example.com", "password": "secret" }
```

### Login Response (key fields)
The refresh endpoint returns the same shape.
```json
{
  "userId": "<uuid>",
  "ownerOrganizationId": "<uuid>",
  "accessJwt": {
    "token": "<JWT>",
    "expiration": "2026-01-01T12:00:00Z"
  },
  "refreshJwt": {
    "token": "<refresh-JWT>",
    "expiration": "2026-01-02T12:00:00Z"
  }
}
```
`expiration` is an ISO 8601 date-time string, not a duration. `refreshJwt` can be `null` while an MFA or password-reset step is pending.

### Refresh Request Body
```json
{ "refreshToken": "<refreshJwt.token>" }
```

### OTP Flow
```json
// Step 1 — Generate OTP
POST /ums/v2/users/otp/generate
{ "username": "user@example.com" }
// Response: { "requestId": "...", "maskedPhone": "+1***1234" }

// Step 2 — Login with OTP
POST /ums/v2/users/otp/login
{ "requestId": "...", "otpCode": "123456" }
// Response: same as standard login
```

---

## Patients — Organization Service

| Method | Path | Description |
|---|---|---|
| GET | `/organization/v1/users/patients` | List patients. Supports `?page=&pageSize=&searchRequest=` |
| GET | `/organization/v1/users/patients/{id}` | Get single patient by ID. |
| POST | `/organization/v1/users/patients` | Create a new patient (requires template ID). |
| PATCH | `/organization/v1/users/patients/{id}` | Update patient fields. |
| DELETE | `/organization/v1/users/patients/{id}` | Delete patient. |
| GET | `/organization/v1/users/patients/{id}/observations` | Get observations for a patient. |

### Create Patient Body (minimal)
```json
{
  "_templateId": "your_patient_template_id",
  "_name": {
    "firstName": "Jane",
    "lastName": "Doe"
  },
  "_dateOfBirth": "1990-01-15",
  "_email": "jane@example.com",
  "_ownerOrganization": {
    "id": "your_organization_id"
  }
}
```

### List Response Structure
```json
{
  "data": [ { "_id": "...", "_name": { "firstName": "...", "lastName": "..." }, ... } ],
  "metadata": { "page": 1, "pageSize": 25, "count": 100 }
}
```

### Observations Query Parameters
- `?from=<ISO8601>` — start time filter
- `?to=<ISO8601>` — end time filter
- `?observationType=<type>` — filter by observation type
- `?page=&pageSize=` — pagination

---

## Caregivers — Organization Service

| Method | Path | Description |
|---|---|---|
| GET | `/organization/v1/users/caregivers` | List caregivers. |
| GET | `/organization/v1/users/caregivers/{id}` | Get single caregiver. |
| POST | `/organization/v1/users/caregivers` | Create caregiver (requires template ID). |
| PATCH | `/organization/v1/users/caregivers/{id}` | Update caregiver. |
| DELETE | `/organization/v1/users/caregivers/{id}` | Delete caregiver. |

---

## Organizations — Organization Service

| Method | Path | Description |
|---|---|---|
| GET | `/organization/v1/organizations` | List all organizations (manufacturer-level). |
| GET | `/organization/v1/organizations/current` | Get the current user's organization. |
| GET | `/organization/v1/organizations/{id}` | Get org by ID. |
| POST | `/organization/v1/organizations` | Create a new organization. |
| PATCH | `/organization/v1/organizations/{id}` | Update organization. |

---

## Devices — Device Service

| Method | Path | Description |
|---|---|---|
| GET | `/device/v2/devices` | List devices. Supports pagination. |
| GET | `/device/v2/devices/{deviceId}` | Get device by ID. |
| POST | `/device/v2/devices/templates/{templateName}` | Register a new device (template name in URL path). |
| PATCH | `/device/v2/devices/{deviceId}` | Update device fields. |
| DELETE | `/device/v2/devices/{deviceId}` | Delete device. |

### Create Device Body (minimal)
```json
{
  "_ownerOrganization": {
    "id": "your_organization_id"
  },
  "_id": "SN-001234"
}
```
> Note: The template name goes in the URL path (`POST /device/v2/devices/templates/{templateName}`), not in the body.

---

## Usage Sessions (Measurement Sessions) — Device Service

Sessions represent a monitoring or measurement period on a device.

| Method | Path | Description |
|---|---|---|
| POST | `/device/v1/devices/{deviceId}/usage-sessions/usage-type/{usageType}` | Start a session. |
| GET | `/device/v1/devices/{deviceId}/usage-sessions` | List sessions for a device. |
| GET | `/device/v1/devices/{deviceId}/usage-sessions/{sessionId}` | Get session details. |
| PATCH | `/device/v1/devices/{deviceId}/usage-sessions/{sessionId}` | Update or end a session. |
| GET | `/device/v1/devices/{deviceId}/usage-sessions/{sessionId}/measurements` | Get measurements for a session. |

### Start Session Body
```json
{
  "_startTime": "2025-01-15T10:00:00.000Z",
  "_state": "ACTIVE",
  "_patient": { "id": "patient-id-here" }
}
```

### End Session Body
```json
{
  "_endTime": "2025-01-15T10:30:00.000Z",
  "_state": "DONE",
  "_summary": { "notes": "Session complete" }
}
```

---

## Files / Attachments — Organization Service

| Method | Path | Description |
|---|---|---|
| POST | `/organization/v1/files` | Upload a file (`multipart/form-data`). |
| GET | `/organization/v1/files/{fileId}` | Download a file. |
| DELETE | `/organization/v1/files/{fileId}` | Delete a file. |

---

## Firmware / OTA — Device Service

| Method | Path | Description |
|---|---|---|
| GET | `/device/v1/firmware` | List available firmware versions. |
| POST | `/device/v1/firmware` | Upload a new firmware version. |
| POST | `/device/v1/devices/{deviceId}/firmware/update` | Trigger OTA update for a device. |

---

## Alerts & Notifications — Organization Service

| Method | Path | Description |
|---|---|---|
| GET | `/organization/v1/alerts` | List alerts. |
| GET | `/organization/v1/alerts/{id}` | Get alert by ID. |
| PATCH | `/organization/v1/alerts/{id}` | Acknowledge or update alert. |

---

## Common Request Headers

```
Content-Type: application/json
Authorization: Bearer <accessJwt.token>
```

---

## Common Error Responses

```json
{ "error": "UNAUTHORIZED", "message": "Token expired or invalid" }
{ "error": "FORBIDDEN", "message": "Insufficient ABAC permissions" }
{ "error": "NOT_FOUND", "message": "Entity not found" }
{ "error": "VALIDATION_ERROR", "message": "...", "details": [...] }
{ "error": "TOO_MANY_REQUESTS", "message": "Rate limit exceeded" }
```

## Error Status Reference

| HTTP Status | BioT Error | Meaning | Recommended Action |
|---|---|---|---|
| 401 | UNAUTHORIZED | Token expired or invalid | Refresh token, retry once |
| 403 | FORBIDDEN | ABAC permission denied | Surface to user — expected behavior |
| 404 | NOT_FOUND | Entity does not exist | Handle gracefully |
| 422 | VALIDATION_ERROR | Request body invalid | Check fields against template schema |
| 429 | TOO_MANY_REQUESTS | Rate limited | Exponential backoff (start at 1s) |
| 500–503 | SERVICE_ERROR | BioT service error | Log details, surface to user |

---

## Pagination

All list endpoints follow the same convention:
- Query: `?page=1&pageSize=25&searchRequest=<URLencoded JSON filter>`
- Response: `{ "data": [...], "metadata": { "page": 1, "pageSize": 25, "count": 500 } }`

### Search / Filter

The `searchRequest` parameter accepts a URL-encoded JSON filter object. Example:
```json
{
  "filter": {
    "and": [
      { "eq": { "_status": "ACTIVE" } }
    ]
  }
}
```

---

## Template Custom Fields

Custom fields are namespaced by template ID. If your template is `cardiac_monitor`:
- Built-in fields: `_id`, `_name` (object with `firstName`/`lastName`), `_email`, `_status`, `_creationTime`
- Custom fields: `cardiac_monitor_heartRate`, `cardiac_monitor_spo2`, etc.

Always check your BioT template configuration to confirm exact field names. The
OpenAPI spec can be downloaded from your BioT dashboard for full field coverage.

---

*General platform overview & integration guidelines: https://docs.biot-med.com/docs/general*
*Full interactive REST API reference (authoritative): https://docs.biot-med.com/reference/getting-started*
*REST API guide: https://docs.biot-med.com/docs/biot-rest-api*
*Postman collection: https://www.postman.com/biot-team/biot-examples/overview*
