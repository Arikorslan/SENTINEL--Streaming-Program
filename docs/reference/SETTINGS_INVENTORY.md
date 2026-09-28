# Settings inventory — 0.1.9

Admin-only. Both dashboards render these validated controls from the same backend schema.

| Field | Group | Apply mode | Limits / description |
|---|---|---|---|
| `max_cameras` | Capture and system | Live / next use | 1–64.  |
| `quota_gb` | Recording and storage | Live / next use | 1–100000.  |
| `retention_days` | Recording and storage | Live / next use | 1–3650.  |
| `session_hours` | Capture and system | Live / next use | 1–168.  |
| `default_recording` | New-camera defaults | Live / next use |  |
| `default_motion` | New-camera defaults | Live / next use |  |
| `default_ai` | New-camera defaults | Live / next use |  |
| `camera_networks` | Camera networks and trusted hosts | Live / next use | Allowed camera CIDRs; one per line. Changes affect future enrollment, not existing streams. Unsafe destinations stay blocked. |
| `configured_hosts` | Camera networks and trusted hosts | Live / next use | Exact trusted hostnames, one per line. Allows their RTSP ports; use per-port host approvals for narrower access. |
| `default_fps` | New-camera defaults | Live / next use | 1–20. New-camera processing/recording FPS; not source FPS. |
| `default_motion_threshold` | New-camera defaults | Live / next use | 0.001–1. New-camera fraction of changed pixels needed for motion. |
| `default_port` | New-camera defaults | Live / next use | 1–65535. New-camera RTSP port; full URLs override this. |
| `default_onvif_port` | New-camera defaults | Live / next use | 1–65535.  |
| `default_usb_index` | New-camera defaults | Live / next use | 0–15.  |
| `default_path` | New-camera defaults | Live / next use | New-camera path only. Do not put credentials or query tokens here. |
| `segment_seconds` | Recording and storage | Live / next use | 10–600. A recording appears only after a segment finishes and is encoded. No audio. |
| `min_free_mb` | Recording and storage | Live / next use | 64–1048576. Recording pauses below this free-disk threshold (MiB). |
| `encoder_timeout` | Recording and storage | Live / next use | 10–600. Maximum seconds to finalize a recording segment. |
| `preview_width` | Capture and system | Live / next use | 160–1920. Maximum processed video width. Applies after camera reconnect/restart; affects recordings too. |
| `preview_height` | Capture and system | Live / next use | 90–1080. Maximum processed video height; after reconnect/restart. |
| `jpeg_quality` | Capture and system | Live / next use | 30–95.  |
| `reconnect_seconds` | Capture and system | Live / next use | 1–120.  |
| `open_timeout_ms` | Capture and system | Live / next use | 1000–60000. RTSP open timeout. Used on next connection. |
| `read_timeout_ms` | Capture and system | Live / next use | 1000–60000. RTSP read timeout. Used on next connection. |
| `motion_cooldown_seconds` | Motion and AI detection | Live / next use | 1–3600.  |
| `ai_interval_seconds` | Motion and AI detection | Live / next use | 1–300.  |
| `ai_confidence` | Motion and AI detection | Live / next use | 0.05–0.99.  |
| `event_retention_days` | Logs and activity retention | Live / next use | 1–3650. Automatic activity/alert retention; audit retention stays 90 days. |
| `log_max_mb` | Logs and activity retention | Live / next use | 1–100. Application log rotation size (MiB). |
| `log_backups` | Logs and activity retention | Live / next use | 1–20.  |
| `ffmpeg_path` | Deployment — restart required | Restart | RESTART: trusted local FFmpeg executable, e.g. C:\ffmpeg\bin\ffmpeg.exe. Blank searches backend PATH. |
| `ai_model` | Deployment — restart required | Restart | RESTART: trusted local AI model file. Loading a model can execute code; do not use untrusted downloads. |
| `secure_cookies` | Deployment — restart required | Restart | RESTART: enabled for HTTPS. Disabling is for loopback development only. |
| `allowed_origins` | Deployment — restart required | Restart | RESTART: exact HTTP(S) browser origins, one per line. Include your dashboard origin to avoid lockout. |
| `rtsp_transport` | Deployment — restart required | Restart | RESTART: TCP (recommended) or UDP for native RTSP capture. |
| `listen_host` | Deployment — restart required | Restart | RESTART via supplied launcher: bind IP; 0.0.0.0 exposes all IPv4 interfaces. Use firewall/VPN/HTTPS. |
| `listen_port` | Deployment — restart required | Restart | 1024–65535. RESTART via supplied launcher: backend port. Also update browser origin and desktop backend URL. |

“Live / next use” does not imply a change to existing camera feature choices. New-camera defaults apply only to new cameras; preview size and RTSP timeouts apply on reconnect. Network rules affect future enrollment. Audit retention remains 90 days and is not cleared by these maintenance actions. The data directory cannot be migrated live. Backend URL is a per-desktop login setting, not a shared server preference. No arbitrary OS environment variables, secrets, TLS private keys or native-library internal constants are exposed.
