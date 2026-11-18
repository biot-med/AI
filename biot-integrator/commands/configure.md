---
description: Configure BioT integration settings (REST API URL and other parameters)
argument-hint: []
---

Walk the user through configuring their BioT integration settings by collecting required parameters one at a time using `AskUserQuestion`. Save the resulting configuration and show the user how to apply it.

## Step 1 — Collect the REST API Base URL

Use `AskUserQuestion` to ask:

**Question**: "What is your BioT REST API base URL?"
**Header**: "REST API URL"

Provide these options as starting points, but always allow a free-text answer:
- `https://api.biot-med.com` — BioT production environment (most common)
- `https://api.staging.biot-med.com` — BioT staging / pre-production environment
- `https://api.dev.biot-med.com` — BioT development environment

If $ARGUMENTS already contains a URL (e.g. `/configure https://my-tenant.biot-med.com`), skip this question and use that value directly.

**Validation**: The value must start with `https://`. If the user provides a URL starting with `http://`, warn them:
> "BioT requires HTTPS. I've updated the URL to use `https://` — please confirm this is correct."
and show the corrected URL for confirmation before continuing.

Strip any trailing slash from the URL before saving.

## Step 2 — Display Configuration Summary

After collecting all parameters, display a clear summary:

```
✅ BioT Integration Configuration
──────────────────────────────────
REST API Base URL:  <value>
```

## Step 3 — Show How to Apply the Configuration

Explain how to use this value in each supported integration style:

### Environment variable (recommended for all environments)
```bash
export BIOT_API_BASE_URL="<value>"
```
Or add to a `.env` file (never commit this file to version control):
```
BIOT_API_BASE_URL=<value>
```

### JavaScript / TypeScript
```js
const BIOT_API_BASE_URL = process.env.BIOT_API_BASE_URL || "<value>";
```

### Python
```python
import os
BIOT_API_BASE_URL = os.environ.get("BIOT_API_BASE_URL", "<value>")
```

## Step 4 — Next Steps

After showing the configuration, prompt the user:

> "Would you like me to generate the authentication module next? Run `/auth` to get a ready-to-use login, refresh, and logout implementation pre-configured with this base URL."
