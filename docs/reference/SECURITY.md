# Security model and remaining risks

This is a reference application, not an independently audited or hardened commercial release. A dependency scan cannot establish absence of vulnerabilities. Treat cameras, codecs, network services and stored footage as sensitive attack surfaces.

## Implemented controls

- No default credentials or remote first-user bootstrap. User administration is local CLI-only.
- Argon2id password hashing through argon2-cffi; generic login errors and a dummy hash for unknown users.
- Random session tokens (32 random bytes), stored as SHA-256 digests, eight-hour expiration, logout revocation, password-reset session revocation.
- HttpOnly, SameSite=Strict browser cookie, Secure by default; Qt bearer tokens held in memory. The web client also keeps the login bearer token in memory. When cookies cannot authenticate, it stores that token in tab-scoped sessionStorage until logout/expiry to survive reloads. This fallback is JavaScript-readable and therefore has greater XSS exposure than HttpOnly cookies; it is not localStorage. Keep CSP/TLS enforced. If all browser storage is blocked, in-memory login works but reload requires sign-in. The isolated Arena wrapper permits embedding and uses partitioned SameSite=None Secure cookies; production defaults remain unchanged.
- No anonymous camera/image/video/event endpoints; role checks protect configuration/PTZ/audit.
- CSRF-protective custom header for mutations, explicit browser-origin allowlist, no CORS. JSON mutation bodies limited to 16 KiB after HTTP parsing.
- Fixed asset allowlist, restrictive self-only CSP, frame embedding blocked, nosniff and no-store response headers.
- Numeric IP camera targets with explicit CIDR allowlist. Loopback, link-local, multicast and unspecified targets rejected; no arbitrary file/URL capture sources supplied by the API.
- Camera credentials URL-encoded before RTSP connection, configuration Fernet-encrypted on disk, not returned by list APIs. SQL values are parameterized.
- Generated media filenames; playback uses DB lookup rather than user-provided file paths; no shell invocation of FFmpeg.
- ONVIF transport checks each requested service URL against configured camera IP and ONVIF port, including requests following redirects.
- PTZ input bounds, short device timeout and a stop attempt in `finally`.
- Login attempts limited to 10/minute per observed client address; process-local and bounded in memory.
- Admin/operator activities and authentication attempts recorded in local audit metadata.

## Important limits

1. **Use VPN + TLS + firewall.** Origin validation is not a network access control. Do not expose the app directly to public internet based on these safeguards alone. Nonbrowser clients can omit Origin; they still require valid authentication for camera data.
2. **Local key protection:** `credentials.key` is next to the database. Encryption protects database-only disclosure, not compromise of the server/account/full backup. A missing key with an existing database makes stored credentials unreadable. Protect and back up both; never commit either to source control.
3. **Footage is not encrypted by this application.** Use full-disk encryption, restricted ACLs and encrypted backups. Camera IP/name, events and audit metadata are also not encrypted. Application users can save the footage they are authorized to view.
4. **Privileged camera enrollment creates network reachability.** Narrow CIDRs to actual cameras, restrict outbound traffic at the OS/VLAN firewall, and segment cameras from management systems. Do not permit arbitrary internal address ranges in a hosted multi-tenant deployment. This is single-tenant software.
5. **Native dependencies parse untrusted media.** OpenCV/FFmpeg and optional AI dependencies need patching and process isolation. An authenticated or compromised camera can send hostile media or oversized frames. The current decode worker is not sandboxed. Native library error output may contain connection details, including URLs on some builds; keep logs restricted and review/redact before sharing. There is no guarantee of credential redaction in third-party/native stderr.
6. **No MFA/SSO, per-camera ACL, account lockout, device enrollment approval, tamper-evident audit, KMS or external secret store.** All viewers see all cameras and recordings. Local administrators can modify audit records.
7. **Resource protections are limited.** No per-user frame bandwidth cap, global API concurrency limiter, full ingress DoS defense, quota for unfinished media or distributed rate limiter. Body limits happen after the ASGI server receives data; configure edge request/concurrency/time limits.
8. **Optional model trust:** obtain weights from trusted sources and review model/code licensing. Loading some model formats can execute code. There is no uploaded-model API.
9. **Data lifetime:** deleted camera credentials disappear from logical rows, not necessarily SQLite/WAL/storage remnants. For secure erasure use storage encryption and key/device lifecycle procedures. Database backups also preserve deleted users/sessions; revoke sessions when restoring.
10. **No safety guarantee:** connectivity failure can prevent a PTZ stop; hardware must honor bounded timeouts. Alerts and recordings are not a replacement for an alarm or certified security system.

## Release hardening checklist

- [ ] Independent security review, authorization/CSRF/session/SSRF penetration tests.
- [ ] Outbound egress rules covering RTSP, ONVIF and no unrelated local services.
- [ ] Native capture subprocess sandbox with resource/time limits and restart supervision.
- [ ] MFA/SSO where appropriate, granular permissions and protected audit export.
- [ ] Persistent edge login/bandwidth controls and least-privilege installation.
- [ ] Real TLS and VPN validation with denied-client tests.
- [ ] Secret rotation, incident drills, encrypted backup/restore drills.
- [ ] Dependency/container/OS vulnerability scans at every release, SBOM and signed artifacts.
- [ ] Privacy impact review and retention policy approved for the intended jurisdiction.

## Reporting a suspected issue

Stop exposing the affected service, preserve restricted logs, revoke sessions/rotate affected credentials, and notify your product's security owner. A public security contact/response process has not been set up by this generated project; establish one before commercial distribution. Do not publish footage, camera passwords, session tokens, model secrets or encryption keys in bug reports.
