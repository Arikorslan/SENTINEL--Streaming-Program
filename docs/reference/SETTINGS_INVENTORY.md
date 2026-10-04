# Settings inventory — 0.3.0

Admin-only. Both dashboards render these validated controls from the same backend schema; this
table is generated from that schema (`server/settings.py`), so it lists every field, its section,
when a change takes effect, its limits and its default. Database values override environment
defaults once saved.

| Field | Section | Applies | Limits, default and description |
|---|---|---|---|
| `max_cameras` | Capture and system | Live / next use | 1–64. Default `8`. |
| `quota_gb` | Recording and storage | Live / next use | 1–100000. Default `20.0`. |
| `retention_days` | Recording and storage | Live / next use | 1–3650. Default `7`. |
| `session_hours` | Capture and system | Live / next use | 1–168. Default `8`. |
| `default_recording` | New-camera defaults | Live / next use | Default `False`. |
| `default_motion` | New-camera defaults | Live / next use | Default `True`. |
| `default_ai` | New-camera defaults | Live / next use | Default `False`. |
| `camera_networks` | Camera networks and trusted hosts | Live / next use | Allowed camera CIDRs; one per line. Changes affect future enrollment, not existing streams. Unsafe destinations stay blocked. |
| `configured_hosts` | Camera networks and trusted hosts | Live / next use | Exact trusted hostnames, one per line. Allows their RTSP ports; use per-port host approvals for narrower access. |
| `default_fps` | New-camera defaults | Live / next use | 1–30. Default `12`. New-camera motion/recording FPS (not the camera's own FPS). Live view speed is set by live stream max FPS. |
| `default_motion_threshold` | New-camera defaults | Live / next use | 0.001–1. Default `0.025`. New-camera fraction of changed pixels needed for motion. |
| `default_port` | New-camera defaults | Live / next use | 1–65535. Default `554`. New-camera RTSP port; full URLs override this. |
| `default_onvif_port` | New-camera defaults | Live / next use | 1–65535. Default `80`. |
| `default_usb_index` | New-camera defaults | Live / next use | 0–15. Default `0`. |
| `default_path` | New-camera defaults | Live / next use | Default `/Streaming/Channels/102`. New-camera path only. Do not put credentials or query tokens here. |
| `segment_seconds` | Recording and storage | Live / next use | 10–600. Default `60`. A recording appears only after a segment finishes and is encoded. No audio. |
| `min_free_mb` | Recording and storage | Live / next use | 64–1048576. Default `512`. Recording pauses below this free-disk threshold (MiB). |
| `encoder_timeout` | Recording and storage | Live / next use | 10–600. Default `90`. Maximum seconds to finalize a recording segment. |
| `preview_width` | Performance and GPU acceleration | Live / next use | 160–1920. Default `960`. Maximum processed video width. Applies after camera reconnect/restart; affects recordings too. |
| `preview_height` | Performance and GPU acceleration | Live / next use | 90–1080. Default `540`. Maximum processed video height; after reconnect/restart. |
| `jpeg_quality` | Performance and GPU acceleration | Live / next use | 30–95. Default `75`. Live view JPEG quality. Lower values use less bandwidth for remote viewing. |
| `live_stream_max_fps` | Performance and GPU acceleration | Live / next use | 1–30. Default `15`. Live view frames per second while someone is watching. Higher is smoother but uses more CPU and bandwidth; lower it for slow remote links or a Raspberry Pi. |
| `max_live_streams` | Performance and GPU acceleration | Live / next use | 1–256. Default `32`. Maximum simultaneous live video streams; extra viewers fall back to snapshots. |
| `hardware_decode` | Performance and GPU acceleration | Live / next use | auto / off / d3d11 / vaapi / mfx. Default `auto`. GPU video decoding for IP cameras: auto tries the GPU and falls back to the CPU; d3d11 = Windows, vaapi = Linux Intel/AMD, mfx = Intel Quick Sync. Applies on the next camera connection. |
| `hardware_encoder` | Performance and GPU acceleration | Live / next use | auto / off / nvenc / qsv / amf / videotoolbox / vaapi / v4l2m2m. Default `auto`. GPU H.264 encoder for recordings: auto tests NVIDIA NVENC, Intel QSV, AMD AMF, VAAPI and Raspberry Pi V4L2 and uses the first that works; any failure falls back to CPU libx264. |
| `reconnect_seconds` | Capture and system | Live / next use | 1–120. Default `5`. |
| `open_timeout_ms` | Capture and system | Live / next use | 1000–60000. Default `5000`. RTSP open timeout. Used on next connection. |
| `read_timeout_ms` | Capture and system | Live / next use | 1000–60000. Default `5000`. RTSP read timeout. Used on next connection. |
| `motion_cooldown_seconds` | Motion and AI detection | Live / next use | 1–3600. Default `15`. |
| `ai_interval_seconds` | Motion and AI detection | Live / next use | 1–300. Default `5`. |
| `ai_confidence` | Motion and AI detection | Live / next use | 0.05–0.99. Default `0.5`. |
| `ai_image_size` | Performance and GPU acceleration | Live / next use | 160–1280. Default `320`. AI input size in pixels (multiple of 32). 320 suits CPUs; 640 detects small/distant objects better and is recommended with a GPU. |
| `ai_device` | Performance and GPU acceleration | Restart backend | auto / cpu / cuda / mps. Default `auto`. AI processor. auto uses an NVIDIA GPU (CUDA) or Apple GPU (MPS) when PyTorch supports it, otherwise the CPU. |
| `event_retention_days` | Logs and activity retention | Live / next use | 1–3650. Default `30`. Automatic activity/alert retention; audit retention stays 90 days. |
| `log_max_mb` | Logs and activity retention | Live / next use | 1–100. Default `5`. Application log rotation size (MiB). |
| `log_backups` | Logs and activity retention | Live / next use | 1–20. Default `5`. |
| `ffmpeg_path` | Deployment — restart required | Restart backend | trusted local FFmpeg executable, e.g. C:\ffmpeg\bin\ffmpeg.exe. Blank searches backend PATH. |
| `ai_model` | Deployment — restart required | Restart backend | trusted local AI model file. Loading a model can execute code; do not use untrusted downloads. |
| `secure_cookies` | Deployment — restart required | Restart backend | Default `True`. enabled for HTTPS. Disabling is for loopback development only. |
| `allowed_origins` | Deployment — restart required | Restart backend | exact HTTP(S) browser origins, one per line. Include your dashboard origin to avoid lockout. |
| `rtsp_transport` | Deployment — restart required | Restart backend | tcp / udp. Default `tcp`. TCP (recommended) or UDP for native RTSP capture. |
| `low_latency_capture` | Performance and GPU acceleration | Restart backend | Default `True`. minimize RTSP buffering for lower live delay. Disable if a camera shows grey or smeared frames. |
| `listen_host` | Deployment — restart required | Restart backend | Default `127.0.0.1`. RESTART via supplied launcher: bind IP; 0.0.0.0 exposes all IPv4 interfaces. Use firewall/VPN/HTTPS. |
| `listen_port` | Deployment — restart required | Restart backend | 1024–65535. Default `8000`. RESTART via supplied launcher: backend port. Also update browser origin and desktop backend URL. |
