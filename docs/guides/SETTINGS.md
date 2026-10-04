# Detailed Settings — Sentinel 0.1.9

Sign in as an administrator and open **Settings** in the browser or PyQt app. Both use the same backend preferences. There are now **37 validated settings**, including camera network CIDRs and environment-backed options. See the complete [field inventory](../reference/SETTINGS_INVENTORY.md).

## Groups and apply behavior
- **System:** camera limit (1–64), recording quota, retention and session lifetime. The limit is not a hardware-capacity guarantee.
- **Networks:** one canonical CIDR per line, such as `192.168.1.0/24`. This replaces the saved allowed-network list for future enrollment. Narrow subnets are recommended; universal routes are rejected. Forbidden loopback/metadata/link-local destinations remain blocked even if inside a configured CIDR. Existing camera streams are not revoked by changing the rules.
- **Hosts:** exact trusted DNS names may be configured, or use the narrower exact host/IP + RTSP port approval workflow. Wildcards/URLs are rejected. Broad configured host entries allow their ports; per-port approvals are safer.
- **New-camera defaults:** recording, motion, AI, FPS, motion threshold, RTSP/ONVIF ports, USB index and path. These do **not** enable recording or change processing on already-enrolled cameras. Use the existing camera feature switches for recording/motion/AI. New Add camera forms also expose FPS and motion threshold.
- **Recording/storage:** segment duration, reserve free space and finalization timeout. Segments appear in the library only after they are finalized. Lower quota/retention can delete older footage at the next cleanup. Quota is best-effort finalized-footage retention, not a hard filesystem reservation; temporary AVI files need extra space.
- **Performance and GPU acceleration (0.3.0):** live-stream frame rate and stream limit, GPU decoding, GPU recording encoder, AI device and AI image size, processed dimensions, JPEG quality and low-latency capture. **Performance / GPU status** shows what is actually in use. See [Performance and GPU](PERFORMANCE.md).
- **Capture:** maximum processed image dimensions, JPEG quality, open/read timeouts and reconnect delay. Dimensions and native open/read timeouts apply on the next camera connection. Recordings are still resized, decoded/transcoded, silent video—not original full-rate bitstreams.
- **Detection:** motion cooldown, AI inference interval/confidence. The existing motion detector and person/vehicle classes remain unchanged. Alerts are in-app, not email/SMS/push notifications.
- **Logs/activity:** rotation size, backup count and activity retention. Decreasing the backup count does not immediately remove previously rotated higher-numbered files; Clear application logs removes all numbered backups. Audit retention remains 90 days.
- **Restart-required deployment:** trusted FFmpeg executable path, trusted AI model path, secure cookies, browser origins, TCP/UDP RTSP transport and listener IP/port. Saved and active values plus pending-restart fields are shown separately.

Save requires confirmation. Reload/Refresh Settings discards unsaved edits; the global refresh asks before doing so. Another administrator's last successful save wins, so reload before editing if others are changing settings. Preferences persist in the `settings` SQLite table and override their corresponding environment defaults after saving. One backend worker remains required.

## Restart-required settings
Stop the backend with Ctrl+C and restart it after saving. Listener changes apply through the supplied `start-server` launcher; raw uvicorn commands still use their explicit CLI host/port. If you change the listener port, update **allowed origins** and the **desktop backend URL** too. Do not expose an unprotected service to the Internet; configure VPN/HTTPS/firewall first.

Paths are on the **backend computer**, not the remote browser/desktop. Use an existing absolute FFmpeg executable or AI model path. Blank FFmpeg path searches the backend's PATH. Only select trusted files: native executables and model deserialization can execute code with the backend service's permissions. A missing/broken AI model now leaves cameras running with AI unavailable and logs an `ai_start_failed` event.

Secure cookies should be on for production HTTPS. HTTP loopback development requires them off for cookie sessions. Keep your current browser origin in the staged list or you may lock yourself out after restart.

## Separate destructive actions
Available in Settings, plus relevant browser tabs and the native tab-action toolbar:

| Action | Required typed phrase | Scope |
|---|---|---|
| Clear application logs | `CLEAR LOGS` | Current structured application log and numbered rotated backups; logging then continues. Not native console/service logs. |
| Clear activity / alerts | `CLEAR ACTIVITY` | Existing motion/detection/error events; detection remains enabled. |
| Delete finalized recordings | `DELETE RECORDINGS` | Files and corresponding finalized recording rows. In-progress segments are not deleted and active recording continues. |

All are admin-only, CSRF-protected and independently confirmed. Cancellation sends no clearing request. **Security audit rows are not cleared**; a maintenance audit event records the action. New logs/events/segments can appear immediately. Open files on Windows or storage permission errors may prevent some deletions; failed files keep their library entries and the result reports the failed count. Back up footage first. This is ordinary filesystem deletion, not forensic secure erasure.

## Refresh everywhere
The browser header has **Refresh tab** on every tab. Native PyQt has **Refresh current tab** in a persistent top toolbar. Recordings/events reload their tables; logs reload their entries; live view refreshes metadata/frames. Playback refresh does not restart the current video. Settings reload requires confirmation to discard unsaved edits. The PyQt app now also has an admin-only **System logs** tab.

## Variables that are intentionally not live-editable
This is an application settings interface, not an editor for arbitrary Windows/Linux environment variables or secret keys.
- **`SENTINEL_DATA`:** moving the active database/encryption key/footage is an offline migration, not a live form edit. Stop all services, back up and copy the **entire** existing data directory, set the service environment or installer `--data-dir` to the new absolute directory, then restart and verify cameras and old recordings. The media directory remains its `media` subfolder. Never generate a replacement key for existing encrypted cameras.
- **`SENTINEL_SERVER_URL`:** per-client setting. Sign out and change the backend URL in the desktop sign-in dialog, or configure it with the installer; one remote client's address should not change all other clients.
- TLS certificates, OS PATH, service permissions, database keys, user credentials and arbitrary native-library options remain host/CLI-managed. Camera credentials stay in encrypted camera enrollment, not global Settings. Hard security limits and audit retention are not removable through this form.

Existing environment-backed fields covered in the UI include `SENTINEL_CAMERA_NETWORKS`, `SENTINEL_CAMERA_HOSTS`, `SENTINEL_MAX_CAMERAS`, `SENTINEL_QUOTA_GB`, `SENTINEL_RETENTION_DAYS`, `SENTINEL_SESSION_HOURS`, `SENTINEL_AI_MODEL`, `SENTINEL_COOKIE_SECURE`, `SENTINEL_ORIGINS`; new optional defaults include `SENTINEL_FFMPEG_PATH`, `SENTINEL_HOST`, `SENTINEL_PORT`. RTSP transport is set through the supported TCP/UDP control rather than arbitrary OpenCV option strings.

## Recovery and upgrade
Back up the whole data directory before updating. Replace source files, preserve `.sentinel-install.json`, `.venv`, data and `credentials.key`, then restart backend and desktop. The Windows spaced-path launcher fix and UTF-8 browser fix are included.

If a saved deployment setting prevents access, stop the backend, back up the database and edit/remove its singleton settings row using trusted local SQLite tooling. `DELETE FROM settings WHERE id=1;` reverts shared preferences to environment/default values on the next fresh process startup; it does not remove cameras or approved targets. Do not delete the database or encryption key. Record your previous listener/origin settings before changing them.
