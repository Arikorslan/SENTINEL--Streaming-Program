# Deployment

## Network topology

```text
Web browser / PyQt6 client
          │ HTTPS over private VPN
          ▼
TLS reverse proxy or Uvicorn TLS (single worker)
          │
FastAPI + SQLite + capture workers ─── local SSD media directory
          │ private LAN / camera VLAN / site-to-site VPN
          ├─ RTSP IP cameras (optional ONVIF)
          └─ server USB webcams
```

Keep RTSP, ONVIF and the backend port off the internet. Use VPN ACLs to restrict client access to the application and server access to only your camera IP/ports. Camera accounts should have only streaming/PTZ privileges, not firmware/admin rights. Disable UPnP on the router and unused camera cloud/P2P features. Use NTP for cameras and host. Encryption of web traffic does **not** encrypt RTSP traffic on the camera LAN.

## Settings

Set these **before** starting either CLI or server. Values are read at import/startup. There is no automatic `.env` loader unless Uvicorn is explicitly launched with `--env-file`.

| Variable | Default | Meaning |
|---|---|---|
| `SENTINEL_DATA` | `sentinel-data` relative to current directory | Prefer an absolute path on protected SSD storage |
| `SENTINEL_ORIGINS` | `https://localhost:8443` | Comma-separated exact browser origins; include port, omit trailing slash |
| `SENTINEL_COOKIE_SECURE` | `1` | HTTPS-only cookie; set `0` only on loopback development |
| `SENTINEL_CAMERA_NETWORKS` | RFC1918 IPv4 ranges | Comma-separated CIDRs, ideally individual camera `/32` IPs |
| `SENTINEL_CAMERA_HOSTS` | empty | Exact trusted DNS names, comma-separated; approved addresses pinned at enrollment |
| `SENTINEL_MAX_CAMERAS` | `8` | Enrollment cap, not a tested throughput guarantee |
| `SENTINEL_QUOTA_GB` | `20` | Soft decimal GB limit on finalized files |
| `SENTINEL_RETENTION_DAYS` | `7` | Finalized media age cutoff |
| `SENTINEL_AI_MODEL` | empty | Trusted local compatible model path; requires AI extra |

A malformed numeric/CIDR setting can prevent startup. Use positive sensible values; config values are trusted operator inputs, not remotely writable. Invalid/missing configured AI models fail startup intentionally instead of silently claiming detection is enabled.

## HTTPS directly with Uvicorn

Obtain a trusted certificate with SAN matching the server DNS name. For a private CA, install the CA on every client including Qt's trust environment. Protect the private key.

```bash
export SENTINEL_DATA=/var/lib/sentinel
export SENTINEL_ORIGINS=https://sentinel.example.internal:8443
export SENTINEL_COOKIE_SECURE=1
export SENTINEL_CAMERA_NETWORKS=192.168.50.10/32,192.168.50.11/32
python -m uvicorn server.app:app --host 0.0.0.0 --port 8443 --workers 1 \
  --no-proxy-headers --ssl-certfile /etc/sentinel/tls/fullchain.pem \
  --ssl-keyfile /etc/sentinel/tls/privkey.pem
```

`0.0.0.0` accepts traffic from all IPv4 interfaces: firewall this port to your VPN/LAN clients only. Use operating-system firewall policy, not just application origin validation. Browser origin checks do not authenticate nonbrowser clients.

## Reverse proxy

Run backend on `127.0.0.1:8000` and terminate TLS at a trusted reverse proxy. `deploy/Caddyfile.example` shows a private-CA template; install its CA in clients or replace it with your valid certificate setup. Set the external HTTPS origin in the backend environment and keep secure cookies enabled. Proxy buffering/timeouts should permit snapshot, live-stream and range requests (see below). The proxy and application must not log Authorization headers, cookies, body passwords or camera credentials.

### Live video streams through a proxy (0.3.0)

Live view uses one long-lived `multipart/x-mixed-replace` response per camera tile
(`GET /api/cameras/{id}/stream`). A proxy that buffers it delivers frames in bursts or not at all,
and the clients then fall back to slower snapshots after a few seconds.

* **Caddy** needs no change: it flushes responses with no `Content-Length` immediately. Do **not**
  set `flush_interval -1`: in that mode Caddy does not cancel the backend request when the viewer
  leaves, so the stream can keep running and hold a stream slot.
* **nginx** honours the `X-Accel-Buffering: no` header that Sentinel sends. To make it explicit:

  ```nginx
  location ~ ^/api/cameras/[^/]+/stream$ {
      proxy_pass http://127.0.0.1:8000;
      proxy_http_version 1.1;
      proxy_buffering off;
      proxy_read_timeout 60s;   # frames arrive continuously; offline cameras close after 20 s
  }
  ```
* **Cloudflare Tunnel and other CDNs** may buffer or cut long responses. Prefer a VPN; if a tunnel
  must be used, expect the snapshot fallback.

Each stream uses one connection. Browsers allow about six HTTP/1.1 connections per site, so the
browser client opens at most four streams and polls snapshots for the rest. `max_live_streams`
(Settings → Performance) caps streams for the whole server.

Use `--no-proxy-headers` unless the proxy trust boundary is explicitly configured. Behind a local proxy, the built-in per-IP login limit groups clients under that proxy address. Add a trusted edge limiter for more precise limits rather than blindly accepting arbitrary forwarded IPs. The current process-local limiter is not a distributed abuse defense.

Do not iframe this application: its CSP and X-Frame-Options intentionally prohibit embedding. Serve at the origin root, not a URL subpath. Multi-origin cookies, cross-site embedding and wildcard CORS are not supported.

## Linux service

1. Create an unprivileged `sentinel` user and install the project and virtual environment under `/opt/sentinel`.
2. Create `/var/lib/sentinel` owned by that user with mode 0700. Set restrictive umask 0077. On a GUI-enabled USB host, give only required video-device access.
3. Create `/etc/sentinel.env` from `deploy/sentinel.env.example` and protect it. Run the admin CLI as the service account with the same data directory.
4. Adapt and install `deploy/sentinel.service` to `/etc/systemd/system/`. It runs a loopback backend intended behind a TLS proxy.
5. `sudo systemctl daemon-reload && sudo systemctl enable --now sentinel`.
6. Verify both `/health` and authenticated camera status, restart behavior, disk usage and camera reconnection.

Use one process/worker. SQLite and in-process workers do not implement a distributed scheduler or shared media ownership.

## Windows service

Use a dedicated standard account and absolute data/executable paths. Set NTFS ACLs so only the service account and administrators can read the database, media and key. A POSIX `chmod` call is **not** a replacement for Windows ACLs. Configure Task Scheduler to run a startup task under that account, or use an independently reviewed Windows service wrapper. Set environment variables in the task/wrapper and use `.venv\Scripts\python.exe -m uvicorn ...` with explicit paths. Test camera access in the non-interactive session; USB camera permissions/drivers may behave differently than in your logged-in desktop. This project does not ship an installer, service manager or signed executable.

## Raspberry Pi 4 / 8 GB

Use 64-bit Raspberry Pi OS, a reliable power supply, active cooling, and an external SSD instead of continuous SD-card recording. Ensure the chosen Python/OpenCV/cryptography wheels support your OS and ARM64 architecture; otherwise use a reviewed build toolchain or compatible Python version. Start with **one low-resolution substream and AI disabled**, then measure capture rate, encode time, CPU temperature and storage behavior before increasing cameras. Eight GB memory does not guarantee multi-camera encode/inference performance. Hardware acceleration, Coral, Hailo and Pi-specific camera drivers are not integrated. Windows and Pi target support is an architectural intention, not completed hardware qualification.

## Docker (Linux backend only)

Build from the repository root:

```bash
docker build -f deploy/Dockerfile -t sentinel:0.1 .
docker volume create sentinel-data
docker run --rm -it -v sentinel-data:/data sentinel:0.1 sentinel-admin admin
docker run -d --name sentinel --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v sentinel-data:/data \
  -e SENTINEL_ORIGINS=https://sentinel.example.internal \
  -e SENTINEL_CAMERA_NETWORKS=192.168.50.10/32 sentinel:0.1
```

Place a host TLS proxy in front. The image runs UID 10001; prepare bind-mount ownership if not using a named volume. Docker USB requires explicitly passing a device and granting its group; do not use privileged mode. Docker Desktop on Windows does not automatically expose built-in webcams. The Docker recipe is supplied but was not built in this workspace. Pin the base image digest and produce an SBOM in your release pipeline.
