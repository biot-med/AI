---
description: Generate a BioT service layer for an entity (patients, devices, etc.)
argument-hint: [entity] [js|ts|python]
---

Generate a BioT service module for the entity and language specified in $ARGUMENTS.

Parse $ARGUMENTS as: `<entity> <language>`

- **entity**: one of `patients`, `devices`, `caregivers`, `organizations`, `sessions`, or `observations`
- **language**: one of `js`, `javascript`, `ts`, `typescript`, or `python`

If the entity is missing or unclear, ask: "Which BioT entity should I generate a service for? (patients, devices, caregivers, organizations, sessions)"
If the language is missing, ask: "Which language — JavaScript, TypeScript, or Python?"

## What to generate

Produce a service module that wraps the BioT auth client (`BioTAuth` in JS/TS, `biot_auth` in Python) to provide one clean function per API operation.

### Entity → Operations mapping

**patients**
- `list(params)` → `GET /organization/v1/users/patients` with optional `page`, `pageSize`, `searchRequest`
- `get(id)` → `GET /organization/v1/users/patients/{id}`
- `create(data)` → `POST /organization/v1/users/patients` (data must include `_templateId`)
- `update(id, data)` → `PATCH /organization/v1/users/patients/{id}`
- `delete(id)` → `DELETE /organization/v1/users/patients/{id}`
- `getObservations(patientId, params)` → `GET /organization/v1/users/patients/{id}/observations`

**devices**
- `list(params)` → `GET /device/v2/devices`
- `get(deviceId)` → `GET /device/v2/devices/{deviceId}`
- `create(templateName, data)` → `POST /device/v2/devices/templates/{templateName}` (template name in URL; body must include `_ownerOrganization` and `_id`)
- `update(deviceId, data)` → `PATCH /device/v2/devices/{deviceId}`
- `delete(deviceId)` → `DELETE /device/v2/devices/{deviceId}`

**sessions** (usage sessions)
- `start(deviceId, usageType, patientId, startTime?)` → `POST /device/v1/devices/{deviceId}/usage-sessions/usage-type/{usageType}`
- `end(deviceId, sessionId, endTime?, summary?)` → `PATCH /device/v1/devices/{deviceId}/usage-sessions/{sessionId}` with `_state: 'DONE'`
- `list(deviceId, params?)` → `GET /device/v1/devices/{deviceId}/usage-sessions`
- `get(deviceId, sessionId)` → `GET /device/v1/devices/{deviceId}/usage-sessions/{sessionId}`
- `getMeasurements(deviceId, sessionId, params?)` → `GET /device/v1/devices/{deviceId}/usage-sessions/{sessionId}/measurements`

**caregivers**
- `list(params)`, `get(id)`, `create(data)`, `update(id, data)`, `delete(id)` → same pattern as patients but at `/organization/v1/users/caregivers`

**organizations**
- `getCurrent()` → `GET /organization/v1/organizations/current`
- `list()` → `GET /organization/v1/organizations`
- `get(id)` → `GET /organization/v1/organizations/{id}`

**observations** (alias for the observations part of patients)
- Generate `getObservations(patientId, params)` with query param helpers for `from`, `to`, `observationType`, `page`, `pageSize`

## Language-specific guidance

**JavaScript**: Export as a plain object literal `const EntityService = { ... }`. Include `module.exports` for Node compatibility.

**TypeScript**: Use a typed class with interface definitions for request/response shapes. Import `BioTAuth` from `./biot-auth`.

**Python**: Use a class `EntityService` that accepts the auth client in `__init__`. Provide a module-level default instance.

## Output format

1. Show the complete service file with clear inline comments
2. Add a **Usage** section with 2–3 concrete examples showing how to call list, get, and create
3. Add a comment noting that `_templateId` is required for create operations — the user must find their template ID in the BioT platform
4. Add a **Custom Fields** note: custom template fields are namespaced (e.g. `myapp_heartRate`) — check the BioT template config for exact names

## Live Test — Required

After generating the service code, **always run a live test** to verify the query actually works:

1. Ask the user for their API base URL and credentials if not already configured (or prompt them to run `/configure` and `/auth`)
2. Execute the primary read operation for the entity (e.g. `list()` for patients, `list()` for devices) against the real BioT API
3. Print the first result (or the count) from the response to confirm connectivity and that field names match what the code expects
4. If the call fails, diagnose the error and fix before declaring success — do not skip this step even when the generated code looks correct
