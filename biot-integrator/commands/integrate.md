---
description: Integrate a UI component to the BioT backend — generates service code and runs a live validation test
argument-hint: [component name, e.g. "device list", "patient list", "add device"]
---

Integrate a UI component to the BioT backend for the component described in $ARGUMENTS.

Parse $ARGUMENTS as a free-form component description, e.g. "device list", "patient list", "add device", "add patient", "device details".

If no component is specified, ask:
> "Which component should I integrate with BioT? Examples: device list, patient list, add device, add patient, device details, patient details, caregiver list, session start, patient observations."

If no language is specified in $ARGUMENTS or context, ask:
> "Which language is your frontend/app using — JavaScript, TypeScript, or Python?"

---

## Step 1 — Resolve the Component

Map the user's description to a **component type** and **entity + operation** pair using the table below.
Match loosely — "list devices", "device table", "device grid" all map to **device-list**.

| User says (examples) | Component type | Entity | Operation |
|---|---|---|---|
| device list, list devices, device table | `device-list` | devices | list |
| patient list, list patients, patient table | `patient-list` | patients | list |
| caregiver list, list caregivers | `caregiver-list` | caregivers | list |
| add device, register device, new device, create device | `add-device` | devices | create |
| add patient, register patient, new patient, create patient | `add-patient` | patients | create |
| add caregiver, new caregiver, create caregiver | `add-caregiver` | caregivers | create |
| device details, device info, single device | `device-detail` | devices | get |
| patient details, patient profile, single patient | `patient-detail` | patients | get |
| update device, edit device | `update-device` | devices | update |
| update patient, edit patient | `update-patient` | patients | update |
| delete device, remove device | `delete-device` | devices | delete |
| delete patient, remove patient | `delete-patient` | patients | delete |
| session start, start session, begin session | `session-start` | sessions | start |
| session end, end session, close session | `session-end` | sessions | end |
| session list, list sessions | `session-list` | sessions | list |
| observations, patient observations, measurement history | `observations` | observations | list |
| organization info, current org | `org-info` | organizations | getCurrent |

If the component cannot be mapped, ask the user to clarify.

---

## Step 2 — Check Configuration

Before generating code, verify that BioT configuration is available:
- If `/configure` has not been run, prompt: "Please run `/configure` first to set your BioT API base URL, or provide it now."
- If `/auth` setup is needed, prompt: "Please run `/auth` to generate the auth module for your project."

If configuration is already in context or the user confirms it, proceed.

---

## Step 3 — Generate the Integration

Generate **focused, production-ready integration code** for the resolved component type. Do not generate the full service — generate only what is needed for this specific component.

### What to produce

Output **two parts**:

#### Part A — Service function(s)

Generate only the function(s) needed for this component, wrapping `BioTAuth.apiFetch` (JS/TS) or the `biot_auth` client (Python). Each function must:
- Include a clear JSDoc / Python docstring
- Handle errors with a meaningful message
- Follow the patterns in the service-patterns reference

#### Part B — UI integration snippet

Show a concise example of how to call the service function from a UI component:
- **JavaScript/TypeScript**: show an async handler (e.g. inside a React `useEffect` or button click handler), including loading and error state
- **Python**: show how to call it from a controller/view function

Use realistic placeholder values (e.g. `templateId`, `orgId`) with comments explaining where to find the real values.

### Component-specific guidance

**device-list / patient-list / caregiver-list**
- Call `list(params)` with `page` and `pageSize` defaults
- Show how to extract `data` and `metadata.count` from the response
- Include a comment about the `searchRequest` filter parameter for advanced filtering

**add-device**
- Show `create(templateName, data)` with the required `_ownerOrganization` and `_id` fields
- Add a prominent comment: "The template name must match a Device Template configured in your BioT platform"
- Include a note that `_id` is the device serial number / unique identifier

**add-patient / add-caregiver**
- Show `create(data)` with required fields: `_templateId`, `_name` (firstName + lastName), `_email`, `_ownerOrganization`
- Add a prominent comment: "_templateId must match a User Template configured in your BioT platform"

**device-detail / patient-detail**
- Show `get(id)` with a note about where the ID typically comes from (e.g. selected from a list)

**update-device / update-patient**
- Show `update(id, data)` with a note that only changed fields need to be included (PATCH semantics)

**delete-device / delete-patient**
- Emphasise that deletion is permanent and show how to add a confirmation step before calling `delete(id)`

**session-start**
- Show `start(deviceId, usageType, patientId)` with the required body fields
- Note: `usageType` must match a usage type configured in the BioT device template

**session-end**
- Show `end(deviceId, sessionId)` with `_state: 'DONE'` and optional summary

**session-list**
- Show `list(deviceId, params)` scoped to a specific device

**observations**
- Show `getObservations(patientId, params)` with from/to/observationType query params

**org-info**
- Show `getCurrent()` — typically called once on login to store the org ID for subsequent calls

---

## Step 4 — Live Validation Test (Required)

After generating the code, run a live test to confirm the integration works against the real BioT API.

### Test execution steps

1. **Confirm credentials** — If `BIOT_API_BASE_URL` and credentials are already configured in context, use them. Otherwise ask:
   - "What is your BioT API base URL? (format: https://api.<env>.biot-med.com)"
   - "Please provide a username and password to run the test (or press skip to generate code only)"

2. **Choose the test strategy** based on the component type — see the table below.

3. **Execute the test** using Python + `requests` in the sandbox:
   - Always start with: Login via `POST /ums/v2/users/login` and store the access token
   - Then run the component-specific test sequence described below
   - Always clean up any data created during the test

4. **Report the result**:
   - ✅ **Success**: show the entity ID returned (for create tests) or the result count (for list/get tests), and confirm field names match what the generated code expects
   - ❌ **Failure**: diagnose the error — wrong template name, bad request shape, auth issue, permission denied — and fix the generated code before declaring success. Do not skip to "done" until the test passes.

5. If the user skips the test, note: "Live test skipped — run `/debug` if you encounter errors after integrating."

---

### Test strategies by component type

#### Read components (list, get, observations, org-info, session-list)

Run the primary read operation and confirm:
- HTTP 200 response
- For list: `data` array is present and `metadata.count` is a number
- For get/getCurrent: the `_id` field is present in the response
- Print the count or the first `_id` to confirm

#### Create components (add-device, add-patient, add-caregiver) — Full round-trip test

For create operations, run the **full create → verify → delete** cycle to validate the actual endpoint URL, template name, and request body all work end-to-end:

**Step 4a — Create**
- Call the create endpoint with minimal test data (use a clearly test-labeled identifier, e.g. `_id: "CLAUDE-TEST-<timestamp>"` for devices, `_email: "claude-test-<timestamp>@test.invalid"` for patients/caregivers)
- Assert HTTP 201 and capture the returned `_id`

**Step 4b — Verify**
- Immediately call the get endpoint for the created entity using the returned `_id`
- Assert HTTP 200 and that the `_id` matches — this confirms the entity was actually persisted

**Step 4c — Delete**
- Call the delete endpoint using the captured `_id`
- Assert HTTP 204 (or 200) — this cleans up the test data and confirms the delete path works too
- If the delete fails for any reason, report the leftover test entity ID clearly so the user can remove it manually

**What this validates end-to-end:**
- The template name is correct (wrong template → 404 or 422 on create)
- The required fields are present and correctly shaped (missing field → 422 VALIDATION_ERROR)
- The auth token has write permissions (missing permission → 403 FORBIDDEN)
- The returned `_id` format is what the generated code expects
- The delete endpoint and path pattern are correct

**If the create step fails:**
- A 404 on `POST /device/v2/devices/templates/{templateName}` means the template name is wrong — ask the user: "What is the exact device template name as configured in your BioT platform?"
- A 422 VALIDATION_ERROR means a required field is missing or malformed — examine the `details` array and fix the generated code
- A 403 FORBIDDEN means the account lacks write permissions — surface this to the user, do not retry

#### Update components (update-device, update-patient)

- Find an existing entity via the list endpoint (use the first result)
- Apply a safe, reversible PATCH (e.g. add a custom field or update a non-critical field)
- Verify the field was updated with a follow-up GET
- Revert the change with a second PATCH to restore the original value

#### Delete components (delete-device, delete-patient)

- Do **not** delete real data
- Instead, create a temporary test entity first (same as the create test above), then delete it
- This validates the delete endpoint, path pattern, and permissions without touching production data

#### Session components (session-start, session-end)

- Requires a real device ID — ask: "Please provide a device ID to use for the session test"
- Start a session, capture the `sessionId`, then immediately end it
- Confirm both calls return the expected HTTP status

#### Write-only with no safe test (edge cases)

If no safe test sequence can be constructed without risk to production data, skip the live test and explain why, then instruct the user to test manually in a sandbox environment.

---

## Step 5 — Summary

After the code and test, provide a brief summary:

1. **What was generated** — component type, entity, operation, language
2. **Files to create** — list the file(s) the user should create (e.g. `devices-service.js`, `DeviceList.jsx`)
3. **Next steps**:
   - Replace placeholder values (template IDs, org IDs) with real values from your BioT platform
   - Run `/auth` if the auth module hasn't been generated yet
   - Run `/configure` to persist the API base URL for future sessions
   - Use `/debug <error>` if any API errors appear at runtime
