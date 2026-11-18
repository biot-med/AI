---
description: Diagnose a BioT API error and explain how to fix it
argument-hint: [error response or description]
---

Diagnose the BioT API error provided in $ARGUMENTS (or pasted in the conversation).

If $ARGUMENTS is empty and no error was pasted immediately before this command, ask: "Paste the BioT API error response (JSON body, HTTP status code, or a description of what went wrong)."

## Diagnosis process

1. **Parse the error** — extract HTTP status code, `error` field, `message` field, and any `details` array from the response body.

2. **Identify the root cause** using this reference:

   | Status | Error field | Root cause |
   |---|---|---|
   | 401 | UNAUTHORIZED | Access token expired or invalid. Refresh the token. |
   | 401 | (any) | User not logged in, or login response was not stored correctly. |
   | 403 | FORBIDDEN | ABAC permission denied. The logged-in user's role lacks access to this resource or action. Not a code error — check the user's permissions in the BioT platform. |
   | 404 | NOT_FOUND | Entity ID does not exist in this tenant, or the URL path is wrong. |
   | 405 | METHOD_NOT_ALLOWED | Wrong HTTP method for this endpoint (e.g. GET instead of POST). |
   | 409 | CONFLICT | Duplicate entity — the entity already exists (e.g. same email or serial number). |
   | 422 | VALIDATION_ERROR | Request body is invalid. Check the `details` array for field-level errors. Usually: missing required field, wrong type, or field name doesn't match the template. |
   | 429 | TOO_MANY_REQUESTS | Rate limit hit. Back off and retry with exponential delay. |
   | 500–503 | SERVICE_ERROR | BioT backend error. Usually transient — retry after a short delay. If persistent, contact BioT support. |
   | CORS error | (browser only) | The BioT tenant CORS policy does not allow requests from this origin. Configure CORS in the BioT platform. |
   | Network error | (no response) | HTTPS required — check that the base URL uses `https://`. Or the base URL is incorrect. |

3. **Provide a clear diagnosis** structured as:
   - **What happened**: Plain English explanation of the error
   - **Why it happened**: The most likely cause given the error and context
   - **How to fix it**: Concrete steps — code snippet if applicable
   - **If the fix doesn't work**: What else to check

4. **For 422 VALIDATION_ERROR specifically**:
   - Parse the `details` array and explain each failing field
   - Remind the user that custom fields must use the template-namespaced name (e.g. `cardiac_monitor_heartRate`, not just `heartRate`)
   - Suggest downloading the OpenAPI spec from the BioT platform dashboard to see all field names and types for their template

5. **For 403 FORBIDDEN**:
   - Clarify that this is ABAC enforcement, not a code bug
   - Advise checking the logged-in user's role and permissions in the BioT platform
   - Note that different user roles (manufacturer admin, caregiver, patient) have different access scopes

6. **After the diagnosis**, ask: "Would you like me to show you the corrected API call?"

## Official Documentation

For further guidance on errors, platform behaviour, or integration concepts:
- **General platform overview & integration guidelines**: https://docs.biot-med.com/docs/general
- **Interactive REST API reference (authoritative)**: https://docs.biot-med.com/reference/getting-started
