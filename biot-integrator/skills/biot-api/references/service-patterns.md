# BioT Service Layer Patterns

Complete service layer implementations for the major BioT entity groups.
These wrap the auth client to expose clean, domain-specific APIs.

---

## JavaScript / TypeScript

### Patient Service
```javascript
// patients-service.js
const PatientService = {
  /** List patients with optional pagination. */
  list: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return BioTAuth.apiFetch(`/organization/v1/users/patients${qs ? '?' + qs : ''}`);
  },

  /** Get a single patient by ID. */
  get: (id) => BioTAuth.apiFetch(`/organization/v1/users/patients/${id}`),

  /** Create a patient. Body must include _templateId. */
  create: (data) =>
    BioTAuth.apiFetch('/organization/v1/users/patients', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /** Partial update. Only include fields to change. */
  update: (id, data) =>
    BioTAuth.apiFetch(`/organization/v1/users/patients/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),

  /** Delete a patient by ID. */
  delete: (id) =>
    BioTAuth.apiFetch(`/organization/v1/users/patients/${id}`, { method: 'DELETE' }),

  /** Get observations for a patient. Supports from/to/observationType/page/pageSize. */
  getObservations: (patientId, params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return BioTAuth.apiFetch(
      `/organization/v1/users/patients/${patientId}/observations${qs ? '?' + qs : ''}`
    );
  },
};
```

### Device Service
```javascript
// devices-service.js
const DeviceService = {
  list: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return BioTAuth.apiFetch(`/device/v2/devices${qs ? '?' + qs : ''}`);
  },

  get: (deviceId) => BioTAuth.apiFetch(`/device/v2/devices/${deviceId}`),

  /** Create a device. templateName is the device template name; data must include _ownerOrganization and _id. */
  create: (templateName, data) =>
    BioTAuth.apiFetch(`/device/v2/devices/templates/${templateName}`, { method: 'POST', body: JSON.stringify(data) }),

  update: (deviceId, data) =>
    BioTAuth.apiFetch(`/device/v2/devices/${deviceId}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),

  delete: (deviceId) =>
    BioTAuth.apiFetch(`/device/v2/devices/${deviceId}`, { method: 'DELETE' }),

  /** Start a usage session on a device. */
  startSession: (deviceId, usageType, { patientId, startTime }) =>
    BioTAuth.apiFetch(
      `/device/v1/devices/${deviceId}/usage-sessions/usage-type/${usageType}`,
      {
        method: 'POST',
        body: JSON.stringify({
          _startTime: startTime || new Date().toISOString(),
          _state: 'ACTIVE',
          _patient: { id: patientId },
        }),
      }
    ),

  /** End a usage session. */
  endSession: (deviceId, sessionId, { endTime, summary = {} } = {}) =>
    BioTAuth.apiFetch(
      `/device/v1/devices/${deviceId}/usage-sessions/${sessionId}`,
      {
        method: 'PATCH',
        body: JSON.stringify({
          _endTime: endTime || new Date().toISOString(),
          _state: 'DONE',
          _summary: summary,
        }),
      }
    ),

  /** Get measurements for a session. */
  getSessionMeasurements: (deviceId, sessionId, params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return BioTAuth.apiFetch(
      `/device/v1/devices/${deviceId}/usage-sessions/${sessionId}/measurements${qs ? '?' + qs : ''}`
    );
  },
};
```

### Caregiver Service
```javascript
// caregivers-service.js
const CaregiverService = {
  list: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return BioTAuth.apiFetch(`/organization/v1/users/caregivers${qs ? '?' + qs : ''}`);
  },
  get: (id) => BioTAuth.apiFetch(`/organization/v1/users/caregivers/${id}`),
  create: (data) =>
    BioTAuth.apiFetch('/organization/v1/users/caregivers', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  update: (id, data) =>
    BioTAuth.apiFetch(`/organization/v1/users/caregivers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  delete: (id) =>
    BioTAuth.apiFetch(`/organization/v1/users/caregivers/${id}`, { method: 'DELETE' }),
};
```

### Organization Service
```javascript
// organizations-service.js
const OrganizationService = {
  getCurrent: () => BioTAuth.apiFetch('/organization/v1/organizations/current'),
  list: () => BioTAuth.apiFetch('/organization/v1/organizations'),
  get: (id) => BioTAuth.apiFetch(`/organization/v1/organizations/${id}`),
};
```

---

## Python

### Patient Service
```python
# patient_service.py
from biot_auth import biot_auth  # or pass the client as a dependency


class PatientService:
    def __init__(self, auth=biot_auth):
        self.auth = auth

    def list(self, page: int = 1, page_size: int = 25, **params) -> dict:
        """List patients with optional pagination."""
        query = {"page": page, "pageSize": page_size, **params}
        return self.auth.get("/organization/v1/users/patients", params=query)

    def get(self, patient_id: str) -> dict:
        """Get a single patient by ID."""
        return self.auth.get(f"/organization/v1/users/patients/{patient_id}")

    def create(self, data: dict) -> dict:
        """Create a patient. data must include _templateId."""
        return self.auth.post("/organization/v1/users/patients", json=data)

    def update(self, patient_id: str, data: dict) -> dict:
        """Partial update. Only include fields to change."""
        return self.auth.patch(f"/organization/v1/users/patients/{patient_id}", json=data)

    def delete(self, patient_id: str) -> None:
        """Delete a patient by ID."""
        return self.auth.delete(f"/organization/v1/users/patients/{patient_id}")

    def get_observations(self, patient_id: str, **params) -> dict:
        """Get observations. Supports from_time, to_time, observation_type, page, page_size."""
        # Rename Python-friendly keys to BioT API keys
        api_params = {}
        if "from_time" in params:
            api_params["from"] = params["from_time"]
        if "to_time" in params:
            api_params["to"] = params["to_time"]
        if "observation_type" in params:
            api_params["observationType"] = params["observation_type"]
        api_params.update({k: v for k, v in params.items()
                           if k not in ("from_time", "to_time", "observation_type")})
        return self.auth.get(
            f"/organization/v1/users/patients/{patient_id}/observations",
            params=api_params,
        )
```

### Device Service
```python
# device_service.py
from datetime import datetime, timezone
from biot_auth import biot_auth


class DeviceService:
    def __init__(self, auth=biot_auth):
        self.auth = auth

    def list(self, page: int = 1, page_size: int = 25) -> dict:
        return self.auth.get("/device/v2/devices", params={"page": page, "pageSize": page_size})

    def get(self, device_id: str) -> dict:
        return self.auth.get(f"/device/v2/devices/{device_id}")

    def create(self, template_name: str, data: dict) -> dict:
        """Create a device. template_name goes in the URL. data must include _ownerOrganization and _id."""
        return self.auth.post(f"/device/v2/devices/templates/{template_name}", json=data)

    def update(self, device_id: str, data: dict) -> dict:
        return self.auth.patch(f"/device/v2/devices/{device_id}", json=data)

    def delete(self, device_id: str) -> None:
        return self.auth.delete(f"/device/v2/devices/{device_id}")

    def start_session(
        self,
        device_id: str,
        usage_type: str,
        patient_id: str,
        start_time: str | None = None,
    ) -> dict:
        """Start a usage session. start_time defaults to now (ISO 8601)."""
        body = {
            "_startTime": start_time or datetime.now(timezone.utc).isoformat(),
            "_state": "ACTIVE",
            "_patient": {"id": patient_id},
        }
        return self.auth.post(
            f"/device/v1/devices/{device_id}/usage-sessions/usage-type/{usage_type}",
            json=body,
        )

    def end_session(
        self,
        device_id: str,
        session_id: str,
        end_time: str | None = None,
        summary: dict | None = None,
    ) -> dict:
        """End a usage session."""
        body = {
            "_endTime": end_time or datetime.now(timezone.utc).isoformat(),
            "_state": "DONE",
            "_summary": summary or {},
        }
        return self.auth.patch(
            f"/device/v1/devices/{device_id}/usage-sessions/{session_id}",
            json=body,
        )

    def get_session_measurements(self, device_id: str, session_id: str, **params) -> dict:
        return self.auth.get(
            f"/device/v1/devices/{device_id}/usage-sessions/{session_id}/measurements",
            params=params,
        )
```

### Organization Service
```python
# organization_service.py
from biot_auth import biot_auth


class OrganizationService:
    def __init__(self, auth=biot_auth):
        self.auth = auth

    def get_current(self) -> dict:
        return self.auth.get("/organization/v1/organizations/current")

    def list(self) -> dict:
        return self.auth.get("/organization/v1/organizations")

    def get(self, org_id: str) -> dict:
        return self.auth.get(f"/organization/v1/organizations/{org_id}")
```

---

## Pagination Helper

### JavaScript
```javascript
/**
 * Fetch all pages from a BioT list endpoint.
 * @param {string} path - API path (e.g. '/organization/v1/users/patients')
 * @param {number} pageSize - Items per page (default 25)
 * @returns {Promise<Array>} All items across all pages
 */
async function fetchAllPages(path, pageSize = 25) {
  let page = 1;
  let allItems = [];
  while (true) {
    const qs = new URLSearchParams({ page, pageSize }).toString();
    const res = await BioTAuth.apiFetch(`${path}?${qs}`);
    allItems = allItems.concat(res.data);
    if (allItems.length >= res.metadata.count) break;
    page++;
  }
  return allItems;
}
```

### Python
```python
def fetch_all_pages(auth, path: str, page_size: int = 25) -> list:
    """Fetch all pages from a BioT list endpoint."""
    page = 1
    all_items = []
    while True:
        res = auth.get(path, params={"page": page, "pageSize": page_size})
        all_items.extend(res["data"])
        if len(all_items) >= res["metadata"]["count"]:
            break
        page += 1
    return all_items
```

---

## Search / Filter Helper

BioT list endpoints accept a `searchRequest` query parameter with a JSON filter:

```javascript
// JavaScript: filter patients by status
const filter = JSON.stringify({
  filter: { and: [{ eq: { _status: 'ACTIVE' } }] }
});
const res = await BioTAuth.apiFetch(
  `/organization/v1/users/patients?searchRequest=${encodeURIComponent(filter)}`
);
```

```python
# Python: filter patients by status
import json, urllib.parse

search = json.dumps({"filter": {"and": [{"eq": {"_status": "ACTIVE"}}]}})
res = biot_auth.get(
    "/organization/v1/users/patients",
    params={"searchRequest": search}
)
```
