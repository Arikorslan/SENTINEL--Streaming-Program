# Architecture and API

## Boundaries

**Control plane:** FastAPI validates JSON, authenticates opaque session tokens, checks roles, and writes SQLite metadata. Camera configurations, including credentials, are Fernet-encrypted at rest with a local key. Credentials are decrypted only to connect/use a camera and are never included in list responses.

**Capture plane:** IP/server-USB cameras use one daemon thread per source opening OpenCV VideoCapture. Agent cameras instead receive a bounded latest-frame queue from authenticated HTTPS uploads; their workers reuse the recording/analysis pipeline without opening a URL/device. IP sources use RTSP/TCP with OpenCV/FFmpeg open/read timeout properties. USB drivers may not honor bounded cancellation. Workers decode and reduce frames, run motion/optional inference, write reduced-resolution video, and cache the latest JPEG. Clients independently poll that cache. No client connection directly exposes RTSP credentials.

**Recording:** OpenCV MJPEG AVI staging → blocking FFmpeg H.264 conversion → SQLite recording row → authenticated range-capable FileResponse. Names are random UUIDs. Media is never mounted as public static files. Crashes may leave unindexed files; see maintenance. Retention is serialized inside the single process.

**Clients:** the browser uses cookies with CSRF-protective custom headers, same-origin requests and no third-party assets. HTML, CSS and JavaScript are separate files in `server/web/`, served through strict fixed asset names. Qt uses QNetworkAccessManager asynchronous requests and bearer sessions in memory; it does not run HTTP calls on the GUI thread.

## API contract

JSON requests for every mutating operation require `X-Sentinel-Client: 1`. If an Origin header exists, it must exactly match `SENTINEL_ORIGINS`. No CORS is enabled. Authentication: `Authorization: Bearer <token>` or `sentinel_session` cookie. Tokens are never accepted in query strings.

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/health` | public | Process liveness, not full capture/storage readiness |
| GET | `/` | public | Static login/dashboard shell; no camera data |
| POST | `/api/login` | public | `{username,password}` → token, username, role + HttpOnly cookie |
| POST | `/api/logout` | authenticated | Revoke current session and clear cookie |
| GET | `/api/me` | authenticated | Current id, username, role |
| GET | `/api/cameras` | viewer+ | Redacted configuration + runtime statuses |
| POST | `/api/cameras` | admin | Camera object → `{id}`; HTTP 201, connection is asynchronous |
| PATCH | `/api/cameras/{id}/features` | operator+ | Boolean subset of `recording`, `motion`, `ai`; stops/restarts worker |
| DELETE | `/api/cameras/{id}` | admin | Stop capture/remove config; keep historical media |
| GET | `/api/cameras/{id}/snapshot` | viewer+ | JPEG, or 503 if no frame in preceding 10 seconds |
| POST | `/api/cameras/{id}/ptz` | operator+ | `{x,y,zoom,duration}`, normalized axes -1..1, duration 0.1..1 second |
| GET | `/api/events?after=0` | viewer+ | Latest 200 events with id greater than `after`, descending |
| GET | `/api/recordings` | viewer+ | Latest 500 finalized recordings, descending |
| GET | `/api/recordings/{id}/video` | viewer+ | H.264 MP4, HTTP byte ranges supported |
| GET | `/api/audit` | admin | Latest 200 audit records |

`after` is a convenience filter, not a guaranteed delivery queue: consumers can miss older events if more than 200 arrive between reads. OpenAPI interactive documentation is disabled. No stable external API versioning guarantee exists yet.

### Camera request example

```json
{
  "name": "Front entrance",
  "kind": "ip",
  "host": "192.168.50.10",
  "port": 554,
  "path": "/Streaming/Channels/102",
  "username": "stream-user",
  "password": "supply-securely",
  "usb_index": 0,
  "onvif_port": 80,
  "recording": false,
  "motion": true,
  "ai": false,
  "motion_threshold": 0.025,
  "fps": 8
}
```

Unknown camera fields are rejected. Paths allow a limited URL-path/query character set. IP hosts must be numeric and in configured CIDRs, excluding loopback/link-local/multicast/unspecified addresses. Credentials are URL-encoded when building RTSP input. If username is blank, RTSP auth is omitted. A camera model requiring a different transport or vendor API requires an adapter rather than sending arbitrary URLs to the backend.

## Data model

- `users`: unique username, Argon2 hash, global role.
- `sessions`: SHA-256 hash of random 256-bit token, user ID, expiry, non-secret public session ID, created/last-seen timestamps and client metadata. An idempotent additive migration upgrades 0.1.0 session tables; a general versioned migration framework remains future work.
- `cameras`: random ID, name, encrypted serialized config.
- `events`: camera ID, kind, details, Unix timestamp.
- `recordings`: random ID, camera ID, generated filename, start timestamp, size.
- `audit`: actor, action, target, Unix timestamp.

SQLite foreign keys protect session ownership; recording/event camera IDs deliberately outlive camera deletion. WAL is enabled. Every helper opens its own connection with transaction commit/rollback. Schema creation is idempotent but there is no numbered migration system yet.

## Scaling and next architecture stage

Do not add multiple Uvicorn workers: every worker would capture the same cameras and race recording/retention ownership. For production-scale VMS work, move capture into supervised isolated processes, use a dedicated RTSP/WebRTC media gateway and a stream-copy segmenter, create a durable recording/event index, add explicit migrations, bounded queues, metric/alert exporters and a background job system. Separate preview, inference and recording pipelines so slow inference never stalls recording. Replace this polling transport before high viewer counts. Add per-camera ACLs, MFA/SSO, a genuine notification delivery service and secure device discovery as separately tested components.

### 0.1.1 session and logging endpoints

See [session/logging guide](../guides/SESSIONS_AND_LOGGING.md) for `/api/sessions`, individual/bulk revocation and the admin-only `/api/logs` endpoint.

### 0.1.3 full RTSP URL enrollment

`POST /api/cameras` also accepts `{ "name": "Front", "rtsp_url": "rtsp://192.168.1.64:554/Streaming/Channels/102" }`. The URL is parsed before typed validation into canonical host, port, path and optional credentials. It overrides host/port/path; URL credentials override separate credentials only when userinfo is present. No redundant raw URL is retained. Network restrictions apply to the parsed host. For backward compatibility, a URL in `host` is also recognized when `rtsp_url` is empty.

Camera-list responses now omit **path**, username, password and raw URL even for administrators: some vendors place credentials/tokens in the path or query. Existing clients here do not rely on the returned path. Validation errors exclude Pydantic's rejected `input`/context values to avoid reflecting credential-bearing URLs. Details are in `RTSP_URLS.md`.

## 0.2.0 component and device API references

See [backend ownership](../../server/README.md), [router responsibilities and device endpoints](../../server/api/README.md), [push integration](../../server/agents/README.md), and [migration/structure](../maintenance/PROJECT_STRUCTURE.md). Device credentials are separate from user sessions; they authorize only their own heartbeat/frame uploads.
