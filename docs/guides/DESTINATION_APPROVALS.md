# Automatic destination approval — 0.1.6

## Add a LAN or remote camera
1. Sign in as an administrator in the PyQt or browser dashboard.
2. Choose **Add camera**, provide a name, and paste the complete `rtsp://` URL (or enter an IP/hostname and port).
3. Save. Sentinel extracts and canonicalizes the hostname/IP and RTSP port automatically.
4. If not already allowed, a confirmation prompt shows **only the destination and port**, never your URL path, password, or query token. Native defaults to No; the browser offers OK/Cancel.
5. Confirm only destinations you trust and are authorized to access. Cancel makes no approval or camera entry. Confirm saves the exact destination/port, then attempts camera enrollment.

Allowed LAN IPs and server-side USB cameras do not require a new approval. Existing environment-approved hostnames remain supported. Approving one port does not approve other ports. An approval permits a connection attempt; it does not make an invalid token/password valid or open a router/firewall.

## Review and forget
Use **Allowed hosts** to see saved approvals and configured rules. **Forget approval** affects future enrollment only. Existing cameras continue running; remove them separately to stop capture. Environment/network rules remain in force, so forgetting a saved approval cannot revoke an independent configured allowance.

Approvals survive backend restarts in the existing SQLite database (`camera_target_approvals` table), with administrator name and timestamp. The schema is added automatically; preserve the existing data directory and encryption key when upgrading. Back up first, stop backend/desktop, install updated source with the provided installers, then restart both. Do not overwrite your runtime data with the source archive.

## Safety and connection limits
- Only admins may check/approve/list/forget destinations; mutations retain the normal CSRF/origin protections.
- Loopback, link-local, multicast, unspecified/reserved destinations and known metadata IPs cannot be approved. Arbitrary network ranges/wildcards cannot be entered as approvals.
- Hostnames resolve on the backend. All returned addresses are checked on approval and enrollment. Mixed safe/forbidden DNS answers are rejected; the initial connection is pinned to a checked IP.
- DNS resolution to private addresses must also satisfy configured networks or a separately approved exact IP. Shared carrier-grade NAT addresses require configured network permission.
- DNS pinning can be incompatible with some virtual-hosted providers. Native media redirects still need deployment-level egress firewall controls; this feature is not an SSRF-proof network sandbox.
- Use VPN routing for private remote cameras and HTTPS for remote dashboard access. Avoid directly exposing camera administration ports to the Internet.
- The supported URL scheme remains `rtsp://`, not `rtsps://` or arbitrary HTTP/vendor links.
- Approval records/audit events contain destination and port, not stream credentials. Enrolled camera configuration is separately encrypted as before.
- If enrollment fails after confirmation, the saved approval remains. Forget it if no longer wanted.

## API
`POST /api/camera-targets/check` accepts the camera form and returns `target`, `port`, `kind`, `approval_required` (USB returns kind/no approval).
`POST /api/camera-targets/approve` accepts `{ "target": "camera.example.com", "port": 554, "confirmed": true }`.
`GET /api/camera-targets` lists saved approvals and configured rules.
`DELETE /api/camera-targets/{id}` forgets a saved approval.
Direct camera creation for an unapproved target returns HTTP 409 with `detail.code = target_approval_required`; unsafe targets return 422. API clients must obtain explicit confirmation rather than silently approving every 409.
