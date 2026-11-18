---
description: Look up a BioT API endpoint by name or purpose
argument-hint: [endpoint name or description]
---

Look up one or more BioT REST API endpoints based on the name or purpose in $ARGUMENTS.

If $ARGUMENTS is empty, ask: "Which BioT endpoint are you looking for? Describe what it does (e.g. 'login', 'list patients', 'start a session', 'get observations')."

## Lookup process

1. Match $ARGUMENTS against the BioT endpoint catalogue. Be flexible — accept partial names, natural language descriptions, or entity names (e.g. "get a patient", "patient observations", "start measurement", "firmware OTA").

2. For each matching endpoint, return:

   **Endpoint card** (one per match):
   ```
   METHOD  /path/to/endpoint

   Description: [what it does]

   Headers required:
     Content-Type: application/json
     Authorization: Bearer <accessToken>    [omit for login/refresh]

   Path parameters:
     {param}  — description

   Query parameters (if any):
     page       — page number (default 1)
     pageSize   — items per page (default 25)
     ...

   Request body (if applicable):
     {
       "field": type  — description (required/optional)
     }

   Response (key fields):
     {
       "field": type  — description
     }

   Example (JavaScript):
     const result = await BioTAuth.apiFetch('/path/...', { method: 'POST', body: JSON.stringify({...}) });

   Example (Python):
     result = biot_auth.post('/path/...', json={...})

   Notes:
     - Any important caveats, ABAC requirements, template fields, etc.
   ```

3. If no match is found, say so clearly and suggest the closest endpoint that might meet the user's need. List the available endpoint groups: Authentication (UMS), Patients, Caregivers, Organizations, Devices, Usage Sessions, Observations, Files, Firmware, Alerts. Always point the user to the authoritative interactive API reference for the full endpoint catalogue: https://docs.biot-med.com/reference/getting-started

4. If the query is ambiguous and matches multiple endpoints, show all matches (up to 4). If more than 4 match, show the 4 most likely and ask the user to clarify.

## Reference: Available Endpoint Groups

Use this to guide matching when $ARGUMENTS is vague:

- **Authentication**: login, refresh-token, logout, otp/generate, otp/login, me
- **Patients**: list, get, create, update, delete, observations
- **Caregivers**: list, get, create, update, delete
- **Organizations**: list, getCurrent, get, create, update
- **Devices**: list, get, create, update, delete
- **Usage Sessions**: start, end, list, get, getMeasurements
- **Files**: upload, download, delete
- **Firmware**: list, upload, OTA update
- **Alerts**: list, get, acknowledge

## Official Documentation

- **General platform overview & integration guidelines**: https://docs.biot-med.com/docs/general
- **Interactive REST API reference (authoritative)**: https://docs.biot-med.com/reference/getting-started
