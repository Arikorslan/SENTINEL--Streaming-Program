# HTTP API modules

Routers are registered in `server/app.py`. Import shared objects from `runtime.py`, not back from the composition root (avoids circular imports).

| Module | Responsibility |
|---|---|
| `dependencies.py` | User session extraction, viewer/operator/admin checks, camera lookup |
| `auth.py` | Login/logout, current user, session inventory/revocation |
| `cameras.py` | Redacted camera list/enrollment/deletion, features, snapshots, PTZ |
| `stream.py` | `GET /api/cameras/{id}/stream`: bounded MJPEG live stream (slots, session recheck, offline close) |
| `library.py` | Events, audit and authenticated recording playback/range requests |
| `network.py` | Camera destination checks and saved administrator approvals |
| `preferences.py` | Runtime settings and settings metadata |
| `maintenance.py` | Logs, separate confirmed clearing, recording diagnostics/self-test/finalization, `GET /api/performance` |
| `agents.py` | Admin-only provisioning plus narrowly scoped device heartbeat/frame ingress |
| `web.py` | Health endpoint, index and an exact three-file browser-asset whitelist |

Use typed request models, bounded bodies and sanitized errors. All mutations require `X-Sentinel-Client: 1`; browser origins must be configured. Devices use a separate bearer-token database, not `dependencies.user`; never let a device token inherit user roles. The list below extends the existing [API reference](../../docs/reference/ARCHITECTURE.md).

| Method/path | Authentication | Meaning |
|---|---|---|
| GET `/api/devices` | admin session | Public status/IDs; no tokens/hashes |
| POST `/api/devices` | admin session | `{name}` → `{id,name,token}`, token shown once, status 201 |
| POST `/api/devices/{id}/rotate` | admin session | Replace credential, reactivate, return replacement once |
| POST `/api/devices/{id}/revoke` | admin session | Reject uploads and clear preview; keep enrollment/media |
| DELETE `/api/devices/{id}` | admin session | Revoke, stop worker, remove device/camera; retain finalized recordings |
| POST `/api/agent/heartbeat` | device bearer | `{status,camera_index?}`; no-camera/disabled does not allocate a camera |
| POST `/api/agent/frame` | device bearer | Raw `image/jpeg`, `X-Capture-FPS: 1–10`; first valid frame allocates its camera |

Heartbeat status: `searching`, `capturing`, `no_camera`, `disabled`, `camera_error`, `stopping`. Camera index is optional, bounded 0–15. Frames: ≤512 KiB, ≤1280×720, baseline/progressive JPEG with one or three components. Invalid data returns 422, wrong type 415, invalid credential 401, capacity 409, rate/decoder backpressure 429. `last_seen` is receipt time, not a trusted client clock; device-reported status is informational, never an authorization input.

Device registration cap: 128. Backend camera limit still applies to first-frame enrollment. Device credentials have no automatic expiry; rotation/revocation is explicit. Provisioning actions are audited by actor/ID, without token values. Deleting a normal camera revokes its linked device. See [push internals](../agents/README.md) for worker behavior and caveats.
