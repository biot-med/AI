# BioT Authentication Patterns

Complete, production-ready authentication implementations for JavaScript/TypeScript and Python.

---

## JavaScript / TypeScript

### BioTAuth Module (IIFE, works in browser and Node.js)

```javascript
// biot-auth.js
// ─── BioT Configuration ────────────────────────────────────────────────────
// Set BIOT_API_BASE_URL to your environment's API URL (https://api.<env>.biot-med.com)
const BIOT_API_BASE_URL = process.env.BIOT_API_BASE_URL
  || window?.BIOT_API_BASE_URL
  || 'https://YOUR_BIOT_API_ENDPOINT';
// ────────────────────────────────────────────────────────────────────────────

const BioTAuth = (() => {
  let accessToken = null;
  let refreshToken = null;
  let refreshTimer = null;

  /** Login with username and password. Returns the full login response. */
  async function login(username, password) {
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(`Login failed [${res.status}]: ${err.message || res.statusText}`);
    }
    const data = await res.json();
    _storeTokens(data.accessJwt.token, data.refreshJwt?.token ?? null, data.accessJwt.expiration);
    return data;
  }

  /** Login with OTP. Step 1: generate OTP. Step 2: login with code. */
  async function otpGenerate(username) {
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/otp/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username }),
    });
    if (!res.ok) throw new Error(`OTP generate failed [${res.status}]`);
    return res.json(); // { requestId, maskedPhone }
  }

  async function otpLogin(requestId, otpCode) {
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/otp/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requestId, otpCode }),
    });
    if (!res.ok) throw new Error(`OTP login failed [${res.status}]`);
    const data = await res.json();
    _storeTokens(data.accessJwt.token, data.refreshJwt?.token ?? null, data.accessJwt.expiration);
    return data;
  }

  /** Refresh the access token using the stored refresh token. */
  async function refresh() {
    if (!refreshToken) throw new Error('No refresh token — please login first');
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/token/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refreshToken }),
    });
    if (!res.ok) {
      accessToken = null;
      refreshToken = null;
      throw new Error(`Token refresh failed [${res.status}] — re-authentication required`);
    }
    const data = await res.json();
    _storeTokens(data.accessJwt.token, data.refreshJwt?.token ?? null, data.accessJwt.expiration);
    return data;
  }

  /** Make an authenticated API call. Handles 401 by refreshing once. */
  async function apiFetch(path, options = {}) {
    if (!accessToken) throw new Error('Not authenticated — call BioTAuth.login() first');
    const response = await _doFetch(path, options);
    if (response.status === 401) {
      // Token expired — refresh and retry once
      await refresh();
      return _doFetch(path, options);
    }
    if (!response.ok) {
      const errBody = await response.json().catch(() => ({}));
      throw new Error(`BioT API error [${response.status}]: ${errBody.message || response.statusText}`);
    }
    // 204 No Content — return null
    if (response.status === 204) return null;
    return response.json();
  }

  /** Logout and clear tokens. */
  async function logout() {
    if (accessToken) {
      try {
        await apiFetch('/ums/v2/users/logout', { method: 'POST' });
      } catch {
        // Best-effort logout
      }
    }
    _clearTokens();
  }

  /** Returns true if the user is currently authenticated. */
  function isAuthenticated() {
    return !!accessToken;
  }

  // ─── Private helpers ─────────────────────────────────────────────────────

  // `expiration` is accessJwt.expiration: an ISO 8601 date-time string
  function _storeTokens(access, refresh_, expiration) {
    accessToken = access;
    refreshToken = refresh_;
    _scheduleRefresh(new Date(expiration).getTime() - Date.now());
  }

  function _clearTokens() {
    accessToken = null;
    refreshToken = null;
    if (refreshTimer) clearTimeout(refreshTimer);
    refreshTimer = null;
  }

  function _scheduleRefresh(expiresInMs) {
    if (refreshTimer) clearTimeout(refreshTimer);
    // Refresh 60 seconds before expiry, minimum 10 seconds
    const delay = Math.max(expiresInMs - 60_000, 10_000);
    refreshTimer = setTimeout(async () => {
      try { await refresh(); } catch (e) { console.warn('Auto-refresh failed:', e); }
    }, delay);
  }

  async function _doFetch(path, options) {
    return fetch(`${BIOT_API_BASE_URL}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${accessToken}`,
        ...(options.headers || {}),
      },
    });
  }

  return { login, otpGenerate, otpLogin, refresh, logout, apiFetch, isAuthenticated };
})();

// Export for Node.js / ES modules
if (typeof module !== 'undefined') module.exports = BioTAuth;
```

### TypeScript Version

```typescript
// biot-auth.ts
const BIOT_API_BASE_URL: string =
  process.env.BIOT_API_BASE_URL ?? 'https://YOUR_BIOT_API_ENDPOINT';

interface JwtToken {
  token: string;
  expiration: string; // ISO 8601 date-time
}

interface LoginResponse {
  userId: string;
  ownerOrganizationId: string;
  accessJwt: JwtToken;
  refreshJwt: JwtToken | null; // null when an MFA / password-reset step is still pending
}

class BioTAuthClient {
  private accessToken: string | null = null;
  private refreshToken: string | null = null;
  private refreshTimer: ReturnType<typeof setTimeout> | null = null;

  async login(username: string, password: string): Promise<LoginResponse> {
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) throw new Error(`Login failed [${res.status}]`);
    const data: LoginResponse = await res.json();
    this.storeTokens(data.accessJwt.token, data.refreshJwt?.token ?? null, data.accessJwt.expiration);
    return data;
  }

  async apiFetch<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
    if (!this.accessToken) throw new Error('Not authenticated');
    const res = await this.doFetch(path, options);
    if (res.status === 401) {
      await this.refreshTokens();
      return this.apiFetch(path, options);
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({})) as { message?: string };
      throw new Error(`API error [${res.status}]: ${err.message ?? res.statusText}`);
    }
    if (res.status === 204) return null as T;
    return res.json() as Promise<T>;
  }

  async logout(): Promise<void> {
    if (this.accessToken) {
      try { await this.apiFetch('/ums/v2/users/logout', { method: 'POST' }); } catch {}
    }
    this.clearTokens();
  }

  isAuthenticated(): boolean {
    return this.accessToken !== null;
  }

  private async refreshTokens(): Promise<void> {
    if (!this.refreshToken) throw new Error('No refresh token');
    const res = await fetch(`${BIOT_API_BASE_URL}/ums/v2/users/token/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refreshToken: this.refreshToken }),
    });
    if (!res.ok) { this.clearTokens(); throw new Error('Refresh failed'); }
    const data: LoginResponse = await res.json();
    this.storeTokens(data.accessJwt.token, data.refreshJwt?.token ?? null, data.accessJwt.expiration);
  }

  private storeTokens(access: string, refresh: string | null, expiration: string): void {
    this.accessToken = access;
    this.refreshToken = refresh;
    if (this.refreshTimer) clearTimeout(this.refreshTimer);
    const expiresInMs = new Date(expiration).getTime() - Date.now();
    const delay = Math.max(expiresInMs - 60_000, 10_000);
    this.refreshTimer = setTimeout(() => this.refreshTokens().catch(console.warn), delay);
  }

  private clearTokens(): void {
    this.accessToken = null;
    this.refreshToken = null;
    if (this.refreshTimer) clearTimeout(this.refreshTimer);
  }

  private doFetch(path: string, options: RequestInit): Promise<Response> {
    return fetch(`${BIOT_API_BASE_URL}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${this.accessToken}`, ...(options.headers ?? {}) },
    });
  }
}

export const BioTAuth = new BioTAuthClient();
```

---

## Python

### BioTAuth Module (synchronous, using `requests`)

```python
# biot_auth.py
import os
import threading
from datetime import datetime, timezone

import requests

BIOT_API_BASE_URL = os.environ.get("BIOT_API_BASE_URL", "https://YOUR_BIOT_API_ENDPOINT")


class BioTAuthClient:
    """Thread-safe BioT authentication client with auto token refresh."""

    def __init__(self, base_url: str = BIOT_API_BASE_URL):
        self.base_url = base_url.rstrip("/")
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._refresh_timer: threading.Timer | None = None
        self._lock = threading.Lock()

    # ─── Public methods ───────────────────────────────────────────────────

    def login(self, username: str, password: str) -> dict:
        """Login with username and password. Returns the full login response."""
        res = requests.post(
            f"{self.base_url}/ums/v2/users/login",
            json={"username": username, "password": password},
        )
        res.raise_for_status()
        data = res.json()
        self._store_tokens(
            data["accessJwt"]["token"],
            (data.get("refreshJwt") or {}).get("token"),
            data["accessJwt"]["expiration"],
        )
        return data

    def refresh(self) -> dict:
        """Refresh the access token. Raises if no refresh token is available."""
        if not self._refresh_token:
            raise RuntimeError("No refresh token — call login() first")
        res = requests.post(
            f"{self.base_url}/ums/v2/users/token/refresh",
            json={"refreshToken": self._refresh_token},
        )
        if not res.ok:
            self._clear_tokens()
            raise RuntimeError(f"Token refresh failed [{res.status_code}] — re-login required")
        data = res.json()
        self._store_tokens(
            data["accessJwt"]["token"],
            (data.get("refreshJwt") or {}).get("token"),
            data["accessJwt"]["expiration"],
        )
        return data

    def api_request(self, method: str, path: str, **kwargs) -> dict | None:
        """Make an authenticated request. Retries once on 401."""
        if not self._access_token:
            raise RuntimeError("Not authenticated — call login() first")
        response = self._do_request(method, path, **kwargs)
        if response.status_code == 401:
            self.refresh()
            response = self._do_request(method, path, **kwargs)
        if response.status_code == 204:
            return None
        response.raise_for_status()
        return response.json()

    def get(self, path: str, **kwargs) -> dict | None:
        return self.api_request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> dict | None:
        return self.api_request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs) -> dict | None:
        return self.api_request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs) -> dict | None:
        return self.api_request("DELETE", path, **kwargs)

    def logout(self) -> None:
        """Logout and clear tokens."""
        if self._access_token:
            try:
                self.post("/ums/v2/users/logout")
            except Exception:
                pass
        self._clear_tokens()

    def is_authenticated(self) -> bool:
        return self._access_token is not None

    # ─── Private helpers ──────────────────────────────────────────────────

    def _do_request(self, method: str, path: str, **kwargs) -> requests.Response:
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._access_token}"
        headers.setdefault("Content-Type", "application/json")
        return requests.request(
            method,
            f"{self.base_url}{path}",
            headers=headers,
            **kwargs,
        )

    def _store_tokens(self, access: str, refresh: str | None, expiration: str) -> None:
        """`expiration` is accessJwt.expiration: an ISO 8601 date-time string."""
        expires_at = datetime.fromisoformat(expiration.replace("Z", "+00:00"))
        expires_in_ms = (expires_at - datetime.now(timezone.utc)).total_seconds() * 1000
        with self._lock:
            self._access_token = access
            self._refresh_token = refresh
            self._schedule_refresh(expires_in_ms)

    def _clear_tokens(self) -> None:
        with self._lock:
            self._access_token = None
            self._refresh_token = None
            if self._refresh_timer:
                self._refresh_timer.cancel()
                self._refresh_timer = None

    def _schedule_refresh(self, expires_in_ms: float) -> None:
        if self._refresh_timer:
            self._refresh_timer.cancel()
        delay_seconds = max((expires_in_ms - 60_000) / 1000, 10)
        self._refresh_timer = threading.Timer(delay_seconds, self._auto_refresh)
        self._refresh_timer.daemon = True
        self._refresh_timer.start()

    def _auto_refresh(self) -> None:
        try:
            self.refresh()
        except Exception as e:
            print(f"[BioTAuth] Auto-refresh failed: {e}")


# Singleton instance for simple use cases
biot_auth = BioTAuthClient()
```

### Python Async Version (using `httpx`)

```python
# biot_auth_async.py
import os
import asyncio
import httpx

BIOT_API_BASE_URL = os.environ.get("BIOT_API_BASE_URL", "https://YOUR_BIOT_API_ENDPOINT")


class BioTAuthClientAsync:
    """Async BioT auth client using httpx."""

    def __init__(self, base_url: str = BIOT_API_BASE_URL):
        self.base_url = base_url.rstrip("/")
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._client = httpx.AsyncClient()

    async def login(self, username: str, password: str) -> dict:
        res = await self._client.post(
            f"{self.base_url}/ums/v2/users/login",
            json={"username": username, "password": password},
        )
        res.raise_for_status()
        data = res.json()
        self._access_token = data["accessJwt"]["token"]
        self._refresh_token = (data.get("refreshJwt") or {}).get("token")
        return data

    async def api_request(self, method: str, path: str, **kwargs) -> dict | None:
        if not self._access_token:
            raise RuntimeError("Not authenticated")
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._access_token}"
        res = await self._client.request(
            method, f"{self.base_url}{path}", headers=headers, **kwargs
        )
        if res.status_code == 401:
            await self._refresh()
            headers["Authorization"] = f"Bearer {self._access_token}"
            res = await self._client.request(
                method, f"{self.base_url}{path}", headers=headers, **kwargs
            )
        if res.status_code == 204:
            return None
        res.raise_for_status()
        return res.json()

    async def _refresh(self) -> None:
        res = await self._client.post(
            f"{self.base_url}/ums/v2/users/token/refresh",
            json={"refreshToken": self._refresh_token},
        )
        res.raise_for_status()
        data = res.json()
        self._access_token = data["accessJwt"]["token"]
        self._refresh_token = (data.get("refreshJwt") or {}).get("token")

    async def logout(self) -> None:
        if self._access_token:
            try:
                await self.api_request("POST", "/ums/v2/users/logout")
            except Exception:
                pass
        self._access_token = None
        self._refresh_token = None

    async def close(self) -> None:
        await self._client.aclose()
```

---

## Usage Examples

### JavaScript
```javascript
// Login and make an API call
await BioTAuth.login('user@example.com', 'password');
const patients = await BioTAuth.apiFetch('/organization/v1/users/patients');
console.log(patients.data);
await BioTAuth.logout();
```

### Python (sync)
```python
from biot_auth import biot_auth

biot_auth.login("user@example.com", "password")
patients = biot_auth.get("/organization/v1/users/patients")
print(patients["data"])
biot_auth.logout()
```

### Python (async)
```python
import asyncio
from biot_auth_async import BioTAuthClientAsync

async def main():
    client = BioTAuthClientAsync()
    await client.login("user@example.com", "password")
    patients = await client.api_request("GET", "/organization/v1/users/patients")
    print(patients["data"])
    await client.logout()
    await client.close()

asyncio.run(main())
```
