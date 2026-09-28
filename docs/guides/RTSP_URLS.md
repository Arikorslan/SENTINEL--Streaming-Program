# Add a camera using a full RTSP link — 0.1.4

The browser and PyQt6 **Add camera** forms now have an **RTSP URL** field.

1. Enter a camera name.
2. Select **IP camera**.
3. Paste your full RTSP link and save/connect. Separate host/port/path fields are unnecessary when a URL is supplied.

Examples (replace IP, username, password and vendor path with your actual values):

```text
rtsp://192.168.1.64:554/Streaming/Channels/102
rtsp://USERNAME:PASSWORD@192.168.1.64:554/Streaming/Channels/102
rtsp://192.168.1.64:8554/live?channel=1&subtype=1
```

The first example has no embedded credentials. If authentication is required, you can fill the separate **Camera username/password** fields instead of putting them in the URL. The common Hikvision channel 1 substream path is `/Streaming/Channels/102`; actual paths and permissions depend on firmware/model. RTSP must be enabled on the camera.

## Credentials and precedence

- A supplied URL overrides the separate IP, RTSP port and path.
- Credentials embedded in the URL override the separate username/password fields.
- If the URL has no userinfo, the separate credentials are used (or left empty for a passwordless endpoint).
- No port means 554. No path means `/`.
- For compatibility, a URL pasted into the old IP field is also parsed when the dedicated URL field is empty.
- The URL field is masked by default; **Show RTSP URL** reveals it locally. Avoid screenshots containing real credentials.

Reserved characters in credentials must be URL-encoded when embedded. For example, the password `my@pass#1` becomes `my%40pass%231`. Other common encodings: `:` → `%3A`, `/` → `%2F`, `?` → `%3F`, `%` → `%25`. Percent-encoded userinfo is decoded once then safely re-encoded for the camera connection. Invalid encodings/control characters are rejected. Using the separate password field avoids manual URL encoding of credentials.

## Network and protocol restrictions

This implementation accepts **`rtsp://`** URLs with a **numeric camera IP** allowed by `SENTINEL_CAMERA_NETWORKS`, or an **explicitly approved hostname** approved in the Add camera confirmation prompt (or configured with `SENTINEL_CAMERA_HOSTS`). HTTP/vendor-cloud/file URLs remain unsupported. `rtsps://` is not enabled in this version. Loopback, link-local and multicast targets remain blocked. New safe public/private IPs outside configured networks require explicit admin approval for their exact address and RTSP port. Do not broadly disable the allowlist. See [destination approvals](DESTINATION_APPROVALS.md).

The backend—not just your browser—must be able to reach that IP/port. A camera on a remote network requires appropriate VPN routing/firewall rules. The Arena sandbox cannot automatically reach your home LAN. A successfully saved URL is not proof that the camera accepted credentials or started streaming.

RTSP enrollment does not automatically discover ONVIF settings. PTZ still requires a compatible camera, enabled ONVIF, the correct ONVIF port and appropriate account permissions. USB cameras use an index, not an RTSP URL; publishing USB as RTSP separately would make it an IP source.

## Storage and redaction

The backend normalizes the URL to canonical fields and encrypts the camera configuration using the existing credential key. It does not retain a redundant raw URL. Camera-list APIs omit username/password **and the full path/query**, because some cameras put authentication tokens in their paths. Invalid-request responses no longer echo rejected input objects containing URLs or passwords. Application logs do not record submitted URLs or bodies.

This does not guarantee that native OpenCV/FFmpeg diagnostics will never print connection URLs. Restrict backend/native logs and review them before sharing, as described in `SECURITY.md`.

## Update

Stop the old backend/desktop, back up your data/key, extract 0.1.3 over the existing project without deleting the data directory, and rerun the appropriate setup script. Use the included launchers and reload the web page. Existing cameras keep their settings; no camera-data migration is required.

If you still get an **Internal error; reference ...**, the reference must be looked up in the server's application log. Adding URL input is not evidence that an unrelated local exception has been fixed. Invalid URL input should now return an actionable validation message instead of being treated as a valid camera target.


## Explicit hostname support (0.1.4)

Set the exact trusted DNS name on the backend before startup. For example, in Windows PowerShell:

```powershell
# Optional preconfiguration; the dashboard approval prompt is easier.
$env:SENTINEL_CAMERA_HOSTS = "rtsp.rtsplink.com"
.\start-server.bat
```

Linux:

```bash
# Optional preconfiguration; the dashboard approval prompt is easier.
export SENTINEL_CAMERA_HOSTS=rtsp.rtsplink.com
bash start-server.sh
```

Multiple names are comma-separated; no wildcard approval is supported. Unapproved names are rejected before DNS lookup. All DNS answers must be permitted: public/global addresses are allowed for the explicitly approved name; private answers must match the configured camera networks; loopback/link-local/multicast/unspecified addresses are rejected. The selected address (IPv4 preferred) is **pinned as the stored host for the initial RTSP connection**. DNS changes therefore require re-enrollment. Native RTSP redirects still require outbound firewall restrictions; this is not an egress sandbox. Hostname-dependent virtual routing may require a dedicated transport adapter because capture uses the pinned numeric address.

Approval does not override the stream provider's authentication. A `401 Unauthorized` response means no video was supplied; obtain a valid token/credentials or resolve the provider's access restrictions. Tokens in query strings stay in encrypted configuration and are not returned by the camera list.
