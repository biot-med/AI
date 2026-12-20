# BioT Integrator Plugin

Integrate any client application with the **BioT medical device cloud backend** via REST API. This plugin gives Claude deep knowledge of BioT's authentication flow, entity model, and endpoints — and adds four slash commands for common integration tasks.

Supports **JavaScript, TypeScript, and Python**.

---

## What's included

### Skill: `biot-api`

Automatically loads when you ask Claude about BioT integration. Covers authentication, all major entities (patients, devices, caregivers, organizations, observations), error handling, pagination, and custom template fields.

Trigger phrases: *"integrate with BioT"*, *"call the BioT API"*, *"BioT authentication"*, *"how do I fetch patients"*, *"BioT error"*, and more.

### Commands

| Command | What it does |
|---|---|
| `/auth [language]` | Generate a complete auth module — login, token refresh, auto-retry on 401, logout |
| `/service [entity] [language]` | Generate a service layer for a BioT entity with CRUD and domain-specific methods |
| `/endpoint-sample [name or description]` | Look up any BioT endpoint — method, path, headers, request/response shape, examples |
| `/debug [error]` | Diagnose a BioT API error and get a plain-English explanation and fix |

---

## Setup

No environment variables are required to install the plugin.

When generating code, the plugin will output a configuration block at the top of each file. Fill in the values for your BioT tenant:

```
BIOT_API_BASE_URL=https://api.<env>.biot-med.com
```

Replace `<env>` with your BioT environment. The API base URL follows the pattern `https://api.<env>.biot-med.com`, and the Console for the same environment is at `https://console.<env>.biot-med.com`.

---

## Usage examples

### Generate an auth module
```
/auth python
```
Produces a ready-to-use `biot_auth.py` with login, auto-refresh, and an authenticated request wrapper.

### Generate a patients service
```
/service patients typescript
```
Produces a TypeScript service class with `list`, `get`, `create`, `update`, `delete`, and `getObservations` methods.

### Look up an endpoint
```
/endpoint-sample start usage session
```
Returns the path, request body schema, and code examples for starting a device usage session.

### Debug an API error
```
/debug {"error":"FORBIDDEN","message":"Insufficient ABAC permissions"}
```
Explains that this is an ABAC permission issue (not a code bug) and advises checking the user's role in the BioT platform.

---

## Supported entities

Patients · Caregivers · Organizations · Devices · Usage Sessions · Observations · Files · Firmware · Alerts

---

## References

- [BioT REST API Guide](https://docs.biot-med.com/docs/biot-rest-api)
- [Interactive API Reference](https://docs.biot-med.com/reference/getting-started)
- [Common Flow Samples](https://docs.biot-med.com/docs/api-common-flows-samples)
- [Postman Collection](https://www.postman.com/biot-team/biot-examples/overview)
