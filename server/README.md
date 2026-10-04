# Backend component

**Public launch contract:** `server.app:app`. Root setup/start scripts and `SENTINEL_DATA` remain compatible. Run one backend process/worker per data directory: capture state, locks and rate limits are in-process.

| Area | Owns | Does not own |
|---|---|---|
| `app.py` | FastAPI composition, router registration, lifespan | Individual endpoint implementations |
| `runtime.py` | One Engine instance and shared mutation/login/PTZ locks | Persistent storage |
| `middleware.py` | Request/body/origin bounds, response headers, sanitized HTTP logs | Endpoint authorization decisions |
| [`api/`](api/README.md) | Typed requests, session/role/device auth, orchestration | Driver loops/UI widgets |
| `models.py`, `rtsp.py`, `target_policy.py` | Camera validation, RTSP URL parsing, approved outbound destinations | Device-upload credentials |
| `store.py`, `security.py` | Additive SQLite schema, transactions, sessions, token hashes, encrypted camera configs | Public credential disclosure |
| `engine.py` | Camera workers, motion/AI/recording/pruning | HTTP parsing |
| `capture.py` | `FrameGrabber`: drains each camera at source speed so live view never lags | Decoding policy |
| `acceleration.py` | GPU decode options, hardware-encoder probe and fallback, AI device choice | Running FFmpeg for segments |
| `encoder.py` | Background segment queue; hardware encoder first, libx264 fallback | Capture or live view |
| [`agents/`](agents/README.md) | Push credentials, bounded JPEG validation, AgentWorker source adapter | Local webcam probing |
| `settings.py`, `config.py` | Validated persisted runtime settings and deployment environment | Agent-side configuration |
| `recording_tools.py`, `maintenance.py` | Diagnostics and controlled maintenance | Silent deletion of security audit history |
| [`web/`](web/README.md) | Bundled same-origin browser assets | Backend secrets |
| `cli.py`, `logging_setup.py`, `ptz.py` | Local admin tools, rotating sanitized logs, optional ONVIF | Remote shell execution |

## Invariants to preserve
- Authenticate every media request; never serve the media directory as static files.
- Do not return camera passwords, RTSP query strings, session hashes or device-token hashes in read APIs.
- Keep mutations under `runtime.mutation_lock` when they affect workers/enrollment. Recheck an uploaded device credential under that lock after JPEG decode and before publishing.
- `CameraInput` only accepts IP/USB enrollment. An agent camera is created internally after a valid authenticated JPEG; do not relax SSRF checks to implement agent support.
- Body cap is 16 KiB except **authenticated POST `/api/agent/frame`**, capped at 512 KiB. High-frequency successes are not logged per frame.
- Every hardware path (decode, encode, AI) must fall back to the CPU without losing frames or recordings. Never add `fflags;nobuffer` to the capture options: they are process-wide and break local MP4 decoding.
- Live streams are bounded by `max_live_streams`; a stream slot must be released on every exit path (disconnect, sign-out, camera removal, offline camera).
- Native decode runs off the ASGI event loop. SQLite scopes commit/rollback through `store.db`.
- Preserve data migration compatibility and credentials.key. Test upgrades on a copied, stopped backend before production.

Code style, typing and exception rules are in [code quality](../docs/maintenance/CODE_QUALITY.md). Changes to the existing core module paths should include compatibility shims or explicit migration notes; tests and external launchers use these import paths. See [structure/migration](../docs/maintenance/PROJECT_STRUCTURE.md) and [API responsibilities](api/README.md).
