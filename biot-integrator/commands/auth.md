---
description: Generate BioT authentication module (login, refresh, logout)
argument-hint: [js|ts|python]
---

Generate a complete BioT authentication module for the language specified in $ARGUMENTS.

If no language is specified, ask the user: "Which language should I generate the auth module for — JavaScript, TypeScript, or Python?"

## What to generate

Produce a self-contained authentication module that includes:

1. **Configuration block** — `BIOT_API_BASE_URL` read from an environment variable, with a clear comment explaining where to find the value (BioT platform → Settings → API)
2. **login(username, password)** — POST to `/ums/v2/users/login`, stores `accessJwt.token` and `refreshJwt.token` (the response has no top-level `refreshToken` and no `expiresIn`)
3. **refresh()** — POST to `/ums/v2/users/token/refresh` with body `{ "refreshToken": <refreshJwt.token> }`; the response has the same shape as login, so update both stored tokens
4. **Auto-refresh scheduling** — refresh 60 seconds before `accessJwt.expiration` (an ISO 8601 date-time string; compute the delay as expiration minus now) (minimum 10s delay); use `setTimeout` (JS) or `threading.Timer` (Python)
5. **apiFetch / api_request** — authenticated wrapper that attaches `Authorization: Bearer <token>`, handles 401 by refreshing once and retrying, raises a clear error on other failures
6. **logout()** — POST to `/ums/v2/users/logout` (best-effort), clears stored tokens
7. **isAuthenticated() / is_authenticated()** — returns whether a valid token is held

## Language-specific guidance

**JavaScript (biot-auth.js)**:
- Use an IIFE pattern so it works in both browser (via `<script>`) and Node.js (via `module.exports`)
- Prefer native `fetch`
- Return the module as `BioTAuth` with public methods: `login`, `logout`, `apiFetch`, `isAuthenticated`

**TypeScript (biot-auth.ts)**:
- Use a class `BioTAuthClient` with typed interfaces for `LoginResponse`
- Export a singleton instance `export const BioTAuth = new BioTAuthClient()`
- Use `RequestInit` and `Response` from the DOM lib

**Python (biot_auth.py)**:
- Synchronous version using `requests`
- Use a class `BioTAuthClient` with a thread lock (`threading.Lock`) for token writes
- Export a module-level singleton `biot_auth = BioTAuthClient()`
- Also mention that an async version using `httpx` is available on request

## Output format

1. Show the complete file with clear inline comments
2. Follow with a short **Usage** section (3–5 lines) showing login → API call → logout
3. Add a **Security Notes** reminder:
   - Tokens are stored in memory — never write them to localStorage (web) or disk files
   - HTTPS only — BioT rejects plain HTTP
   - Never hardcode credentials; use a login form or environment variables
