# Sessions and logging — 0.1.1

## Login-loop fix

Previously the browser discarded the bearer token returned by successful login and relied exclusively on its cookie. Embedded browsers that block the cookie could immediately get 401 on the next API request and return to login.

The web client now uses the returned token for authenticated API, snapshot and playback requests. It probes cookie authentication once after login. When that probe fails, it stores the token and expiry in **tab-scoped sessionStorage**, not persistent localStorage, so reloads in the same tab remain signed in. Tokens are removed on logout, revocation detected by a 401, or expiry. When browser storage is entirely unavailable, memory-based login still works; reloading requires another login. Cookie-capable standalone browsers continue to persist through the HttpOnly cookie.

Security trade-off: the fallback token is accessible to same-origin JavaScript. The self-only CSP and no-external-script design remain enforced, but this fallback is less resistant to XSS token theft than using only HttpOnly cookies. Serve over HTTPS and avoid untrusted extensions/scripts. Do not use shared browser profiles for sensitive installations. For cookie-blocked playback, the client downloads a finalized segment to a browser Blob URL before playing, instead of placing a token in a video URL.

The Arena preview wrapper (outside the production package) uses Secure, SameSite=None, partitioned cookies and permits iframe embedding. The production package keeps SameSite=Strict and frame embedding blocked by default. If an embedded viewer cannot use storage at all, open the preview link as a normal browser tab.

## Sessions panel

All users can see their own active sessions. Administrators can select **Show sessions for all users**.

Each entry includes username, browser/device user-agent, last activity, expiry and a marker for the current session. Client metadata describes what the connecting client claimed; it is not a verified hardware identity. Legacy sessions may show unknown creation/activity fields until used.

- **Revoke session:** immediately invalidates that session on subsequent protected requests.
- **Sign out this session:** revokes the active session and clears the local browser token.
- **Sign out other sessions:** invalidates all of your sessions except the one making this request.
- Maximum **10 active sessions per account**; creating an eleventh evicts the oldest.
- Default absolute expiry: **8 hours**. Set `SENTINEL_SESSION_HOURS` to an integer from 1 to 168 before server startup. This changes newly created session lifetimes, not existing expiries.
- Last activity is updated at most about once per minute to avoid a write for every camera snapshot.
- Sessions persist in SQLite through server restarts and retain their original expiry.
- Changing a user's password with the admin CLI still revokes all their sessions.

Revocation does not erase footage already downloaded or cancel an HTTP response already in flight. The web UI discovers revoked sessions on its next protected request (normally within the next 5-second refresh). Closing a tab does not revoke its backend session; use sign-out or session revocation, especially on shared devices. Browser “restore closed tab” features may restore sessionStorage depending on the browser.

### API

| Endpoint | Access |
|---|---|
| `GET /api/sessions` | Own active sessions, latest 200 |
| `GET /api/sessions?all_users=true` | Admin only; latest 200 active sessions installation-wide |
| `DELETE /api/sessions/{session_id}` | Owner or administrator; ID is not an authentication token |
| `POST /api/sessions/revoke-others` | Revoke caller’s other sessions, preserve current session |
| `GET /api/logs` | Administrator only; latest 100 structured application entries |

Mutation requests still require `X-Sentinel-Client: 1`. Neither raw session tokens nor their stored hashes are returned by session inventory endpoints. The client address in session metadata is the connection address the server observed; behind a proxy it may be the proxy, not the original user. Do not trust arbitrary forwarded-IP headers.

## Logging enabled by default

Structured JSON application logs are written to:

```
<SENTINEL_DATA>/logs/application.jsonl
```

Rotation: **5 MiB per file**, **5 backups** (`application.jsonl.1` through `.5`), approximately 30 MiB total for these files. The log viewer shows the latest 100 complete entries from the last 128 KiB of the current file. Older/rotated entries remain on disk until rotation evicts them.

Events include startup/shutdown, HTTP route/status/duration/request ID, login/logout/audit actions, session revocations, camera worker/status transitions and finalized recording metadata. Successful high-frequency snapshot requests are omitted; snapshot errors are logged. Operational logs are separate from the existing SQLite audit history.

Each API response carries `X-Request-ID` for correlation. Application logs deliberately omit request/response bodies, authentication headers, cookies, passwords, session tokens and URL query strings. Routes are templates rather than arbitrary submitted URLs. Exception logging records only the exception type and request ID to avoid leaking credentials in exception messages/stack traces.

This does **not** control third-party/native OpenCV/FFmpeg output or independently configured proxy/Uvicorn access logs. Restrict those logs and review them before sharing. The preview disables Uvicorn’s separate access log to avoid duplicating request records; application JSON logging stays enabled. No externally forwarded log service or tamper-evident audit sink is implemented.

Logs contain operational identifiers/usernames and session metadata contains client addresses/user-agent strings. Treat these as sensitive metadata, set retention policy and restrict the data directory. The file is mode 0600 on POSIX; protect the enclosing directory (0700 recommended) and set Windows NTFS ACLs explicitly. Rotated files inherit operating-system umask; run with restrictive umask 0077. Disk/permission failure can prevent log creation; include log-writability checks in deployment monitoring.

## Updating

Stop the old server, back up the entire database/key/media directory, replace the source with 0.1.1, and start a single worker. Startup adds session metadata columns/index without dropping existing sessions. No new dependencies are required. For the web client, reload the page to get the new JavaScript (responses are no-store). General schema migration tooling is still a future release requirement.

Regression checks: the session tests in `tests/server/test_api.py` plus `scripts/qa/session_browser_qa.py` against an isolated test account/server. The browser test deliberately removes cookies in a synthetic cross-site iframe, checks persistence across reload, and verifies revocation and logging.
