---
description: Execute a BioT API call against the live backend
argument-hint: [endpoint name or description]
---

Execute a BioT REST API call based on the endpoint name or purpose in $ARGUMENTS.

If $ARGUMENTS is empty, ask: "Which BioT API would you like to run? Describe what it should do (e.g. 'list patients', 'get device', 'start a session', 'login')."

---

## Step 1 — Resolve the Endpoint

Match $ARGUMENTS against the BioT endpoint catalogue (same matching logic as `/endpoint-sample`). Be flexible — accept partial names, natural language, or entity-based descriptions.

If **exactly one** endpoint matches, proceed to Step 2.

If **more than one** endpoint matches, present the candidates using `AskUserQuestion`:
- **Question**: "Which endpoint would you like to run?"
- **Header**: "Choose endpoint"
- Offer up to 4 options, each showing `METHOD /path — description`
- Wait for the user's selection before continuing

If **no match** is found, say so and list the available endpoint groups:
Authentication (UMS), Patients, Caregivers, Organizations, Devices, Usage Sessions, Observations, Files, Firmware, Alerts.
Point the user to https://docs.biot-med.com/reference/getting-started for the full catalogue.

---

## Step 2 — Load or Collect Credentials

Check whether BioT credentials are already stored in `/tmp/.biot-credentials` (a JSON file written by previous runs of this command).

### If the file exists
Load `base_url`, `username`, and `password` from it silently. Do not ask the user again.

### If the file does not exist (or is missing fields)
Collect the following using `AskUserQuestion`, one question at a time only if the value is not already known:

1. **Base URL**
   - Question: "What is your BioT REST API base URL?"
   - Header: "API Base URL"
   - Options: `https://api.biot-med.com` (production), `https://api.staging.biot-med.com` (staging), `https://api.dev.biot-med.com` (dev)

2. **Username**
   - Question: "What is your BioT username (email address)?"
   - Header: "Username"
   - Free text — no preset options

3. **Password**
   - Question: "What is your BioT password?"
   - Header: "Password"
   - Free text — no preset options
   - Remind the user: "Your password will be used only to obtain an access token and will be saved locally for this session."

After collecting all three values, save them to `/tmp/.biot-credentials`:
```python
import json, pathlib
pathlib.Path("/tmp/.biot-credentials").write_text(
    json.dumps({"base_url": BASE_URL, "username": USERNAME, "password": PASSWORD})
)
```

Strip any trailing slash from `base_url` before saving.

---

## Step 3 — Collect Required Inputs

Inspect the resolved endpoint for required inputs. Collect them from the user using `AskUserQuestion` **only for required fields**. Skip optional fields unless they are obviously needed to make the call useful.

### Path parameters
For any `{param}` in the URL path (e.g. `{id}`, `{deviceId}`, `{sessionId}`), ask the user for the value:
- Question: "What is the `{param}` for this request?"
- Header: the param name (e.g. "Patient ID")

### Request body (POST / PATCH)
For each **required** body field, ask using `AskUserQuestion`. Group closely related fields into a single question where natural (e.g. `firstName` + `lastName`). For fields with known fixed values or enumerations, offer them as options.

Common required field hints by entity:
- **Patient / Caregiver create**: `_templateId`, `_name.firstName`, `_name.lastName`, `_email`, `_ownerOrganization`
- **Device create**: `_id` (serial number / unique identifier), `_ownerOrganization`, template name (in URL)
- **Session start**: `usageType`, `patientId`
- **Login**: `username`, `password` (already collected in Step 2 — reuse, do not ask again)

### Query parameters
Do **not** ask for optional query parameters (page, pageSize, etc.) unless the user explicitly mentioned filtering or pagination in $ARGUMENTS.

---

## Step 4 — Execute the API Call

Run the following sequence using Python + `requests` in the sandbox:

### 4a — Authenticate (skip if endpoint is login/refresh itself)

```python
import requests, json

BASE_URL = "<loaded from credentials>"
USERNAME = "<loaded from credentials>"
PASSWORD = "<loaded from credentials>"

login_resp = requests.post(
    f"{BASE_URL}/ums/v2/users/login",
    json={"username": USERNAME, "password": PASSWORD},
    timeout=15
)
login_resp.raise_for_status()
access_token = login_resp.json()["accessJwt"]["token"]
headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
```

If the login itself fails:
- 401: "Invalid username or password. Please check your credentials." — delete `/tmp/.biot-credentials` and ask the user to re-enter.
- Other errors: surface the status code and message clearly.

### 4b — Call the target endpoint

Build the request using the method, path, headers, and any body/params collected in Step 3.
Substitute all `{param}` placeholders in the URL path with the values collected from the user.

```python
resp = requests.<method>(
    f"{BASE_URL}{path}",
    headers=headers,
    json=body,       # only for POST/PATCH
    params=params,   # only if query params were collected
    timeout=15
)
```

---

## Step 5 — Display the Result

### On success (2xx)

Show:
```
✅  HTTP {status_code}

{pretty-printed JSON response, indented 2 spaces}
```

If the response body is a list (`data` array), also show: `→ {count} item(s) returned`

If the response is empty (e.g. 204 No Content), show: `✅  HTTP 204 — No content (operation succeeded)`

### On error (4xx / 5xx)

Show:
```
❌  HTTP {status_code}

{pretty-printed JSON error body}
```

Then apply the same diagnosis logic as `/debug`:
- **401**: Token expired or bad credentials
- **403**: ABAC permission denied — not a code error, check the user's role in BioT platform
- **404**: Entity not found or wrong URL path
- **422**: Validation error — parse `details` array and explain each failing field
- **429**: Rate limit — back off and retry
- **5xx**: BioT backend error — usually transient

After diagnosing, ask: "Would you like me to retry with different inputs, or run `/debug` for a deeper diagnosis?"

---

## Step 6 — Offer Next Steps

After a successful call, suggest one relevant follow-up based on the entity and operation:

| Ran | Suggest |
|---|---|
| List patients / devices | "Run `/endpoint-run get [entity]` with one of the returned IDs to inspect a specific record." |
| Create patient / device | "Run `/endpoint-run update [entity]` with the returned `_id` to modify the new record." |
| Login | "Credentials are saved. Run any other endpoint now." |
| Start session | "Run `/endpoint-run end session` with the returned `sessionId` when you're done." |
| Get observations | "Run `/service observations typescript` to generate a typed service layer for this data." |
