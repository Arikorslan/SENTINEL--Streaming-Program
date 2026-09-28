# Authenticated push-device integration

`agent/` is the separate device-side program. This folder implements only the receiving backend integration.

```text
owner starts agent → authenticated heartbeat → capture subprocess
 → HTTPS JPEG upload → bounds/rate check → bounded native decode
 → recheck active device token under mutation lock
 → allocate/reuse camera → latest-frame queue (capacity 1)
 → AgentWorker → shared motion/AI/recording → normal authenticated snapshots/library
```

- `repository.py`: per-device cryptographically random credentials hashed at rest; public device status; 128-device registration bound.
- `frames.py`: JPEG marker/dimension preflight, 512 KiB byte bound, 1280×720 pixel bound, per-device ~10 FPS ceiling and four concurrent decode slots. No unbounded frame history. Rate cache itself is bounded.
- `worker.py`: source adapter inheriting existing `engine.Worker` analysis/recording. It never calls `VideoCapture` or opens a user-supplied URL. A queue of one frame drops old data under load. FPS or resized dimensions changing finalize the current segment before changing the writer format.
- `../api/agents.py`: admin enrollment/rotation/revoke/remove and device heartbeat/frame orchestration.
- `../store.py`: additive `devices` table migration. The linked camera's encrypted config has internal `kind=agent` and the registration ID, **not its credential**.

No-camera heartbeats consume no camera slot; an existing device/camera association remains if a webcam is disconnected. The agent worker pauses on non-capturing status, clears its snapshot immediately, and finalizes the segment in its worker loop. Without heartbeats or frames it expires input after 10 seconds. The UI's Devices connection label becomes offline after 90 seconds. A revoked device's paused worker/camera stays enrolled until explicitly removed.

Revocation/rotation serialize with final frame delivery, including rechecking the credential digest after decoding, so a previously authenticated in-flight upload cannot publish after its token has been replaced/revoked. Already accepted frames/recordings are not erased. Revoke/delete clears live preview; historical finalized media follows the normal retention/explicit-clear rules.

This is **best-effort low-FPS JPEG push**, not lossless streaming. Native image decoders remain a security boundary: keep OpenCV patched, restrict server ingress, apply reverse-proxy connection/time/bandwidth limits, and use a VPN. Authorized devices can still consume their allowed bandwidth/capacity; the app is not a complete Internet DDoS defense. The single-process deployment requirement remains.

Regression coverage: `tests/test_agents.py` covers scopes, body/dimension limits, rate limiting, revocation races, no-camera capacity and synthetic push → snapshot/motion/real FFmpeg recording. `tests/test_agent_client.py` covers device-side configuration, TLS policy, disabled/no-camera flows, credential rejection and capture cancellation. Physical hardware/network acceptance is separate.
