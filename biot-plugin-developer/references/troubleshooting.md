# Plugin deployment troubleshooting

Ordered by how often each one actually happens. For every issue: the symptom you observe, where to look, the root cause, the fix.

## 1. Cold start: `Runtime.ImportModuleError: Cannot find module 'index' from /var/runtime/index.mjs`

- **Where:** first CloudWatch log stream after deploy.
- **Cause:** the config omitted `runtime`, so the platform defaulted to a **Node** runtime and tried to run your Python zip as JavaScript. (The upload does not reject a missing runtime — it defaults silently.)
- **Fix:** re-upload with `"runtime": "python3.12"` (or the version your pack script targets). Always send `runtime` explicitly.

## 2. Python: `ModuleNotFoundError: No module named '<dependency>'`

- **Where:** CloudWatch, at import time.
- **Causes (check in order):**
  1. Pack script's `TARGET_PY` (in `scripts/pack.py`) doesn't match the config `runtime` — wheels were resolved for the wrong Python; native-extension packages break.
  2. Dependencies weren't vendored: the zip was built by hand instead of via the pack script.
  3. The zip's root is a folder (e.g. `my_plugin/index.py`) instead of the files themselves — `unzip -l plugin.zip` must show `index.py` at the top level.
- **Fix:** align `TARGET_PY` ↔ `runtime`, rebuild via the seed's pack script, re-upload.

## 3. Registered and ENABLED, but never invoked

- **Where:** Console shows the plugin fine; CloudWatch log group has **no new streams** after your test event.
- **Causes (check in order):**
  1. **Subscription shape doesn't match the hook type.** A notification plugin configured with `interceptions` (or vice versa) registers cleanly and never fires. Compare against `plugin-config-schema.md`.
  2. **`apiId` mismatch** for interceptors — the method/path must match the API reference exactly (`POST/organization/v1/users/patients`, including the leading method and no host).
  3. **`actionName` spelling** — copy the exact value from your version's docs or from a working plugin's config in the Console.
  4. **After a BioT platform upgrade:** the plugin can show `enabledState: ENABLED` with its subscription intact, yet the underlying event wiring wasn't recreated. Proven distinguisher: another notification plugin still fires while this one doesn't. **Fix: re-upload the plugin (update with the same config)** — registration recreates the routing.
- **General fix:** re-upload with a corrected/identical config; then trigger the event again and watch for a new log stream.

## 4. Plugin runs but its BioT API calls return `403 ACCESS_DENIED`

- **Where:** your own log lines around the failing call.
- **Cause:** the plugin's auto-provisioned Service User lacks a permission for that specific API, or (after a platform upgrade that moved services/ABAC rules) lost one it used to have. Most BioT APIs are governed by attribute-based access control; a scoped service user can be denied where an admin token succeeds.
- **Fix:** in the Console, find the plugin's Service User and grant the missing permission via its role (or an ABAC rule) — e.g. `read`/`create` on the entity it touches. Re-run; no re-deploy needed.
- **Don't:** work around it by embedding a human user's credentials in the plugin.

## 5. Works locally, times out when deployed

- **Where:** CloudWatch shows the invocation start but `Task timed out after N seconds`.
- **Cause:** cold start + an external round-trip (EHR, algorithm service, large file) exceeds the plugin `timeout`.
- **Fix:** raise `timeout` in the config (seconds, max 900) and re-upload. If the plugin serves a **command** flow, also raise the command's `_timeoutInSeconds` — a short command timeout aborts the flow even when the Lambda would have finished.

## 6. `401` / `Login Failed` from the plugin's own calls to BioT

- **Cause:** the code overrides the auto-set Service User env vars with stale local values, or a `.env` from local development leaked into the zip.
- **Fix:** never ship `.env` in the zip (the seeds' pack scripts exclude it — keep it that way); don't set `BIOT_*` variables in `environmentVariables`. The deployed values stamped by the platform are correct.

## 7. Upload rejected (4XX on POST/PATCH)

- **400 with field errors:** the error body names the offending config field — read it; it is usually a type problem (e.g. `version` as string where an integer is expected) or an unknown key for that platform version.
- **401:** token expired — re-login.
- **403:** the logged-in user isn't an admin on this environment.
- **409 / name conflict:** a plugin with that `name` exists — you meant `PATCH /settings/v2/plugins/{name}`, not POST.
- **405 / 404 on PATCH:** older environments implement only `PUT` on this path. `PUT` is a full replacement — resend the complete config, not just the changed fields.
- **413:** zip too large — vendored dev dependencies or test data got in. Rebuild via the pack script.

## 8. Deleted the plugin but DELETE returned 404

- **Cause:** delete uses the internal resource name: `DELETE /settings/v2/plugins/Plugin-<name>` (with the `Plugin-` prefix).

## 9. Nothing in CloudWatch at all, ever

- **Check:** you're looking at the right log group — search Log Groups for the plugin name (the group carries the `Plugin-` prefix), and the right AWS region/account (use the Console row menu's AWS Console / View Logs links rather than navigating by hand).
- **Check:** the plugin isn't `DISABLED`.

## Escalation checklist (before contacting BioT support)

Collect these five things — they make the ticket answerable in one pass:

1. Environment URL and BioT version.
2. The exact config JSON of the last upload (secrets redacted).
3. The upload response body (or Console screenshot).
4. The CloudWatch log stream of the failing invocation — or a statement that no stream was created, plus the timestamp of the trigger you attempted.
5. What you triggered, and one working plugin on the same environment for contrast (if any).
