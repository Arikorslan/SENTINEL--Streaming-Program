# Maintenance and operations runbook

## Daily / weekly checks

- Verify `/health`, then separately authenticate and inspect camera freshness/status. The health endpoint only proves the process responds.
- Confirm a recent finalized segment for **each enabled camera** and play it. Compare video time/duration with real time. A recording toggle is not proof of successful capture.
- Check `recording_status` for `ffmpeg_missing`, `writer_error`, `encoder_error`, `disk_low`; check AI status and real events if enabled.
- Monitor disk free space, finalized media size, `.avi` staging growth, process memory/CPU, Pi temperature/throttling and camera reconnect logs. External monitoring/alerting must be provisioned separately.
- Inspect audit entries for unexpected logins and configuration/PTZ changes. Audit rows retain 90 days; events retain 30 days. Export if your approved retention policy requires longer history.
- Verify VPN, certificate expiration, camera firmware updates and service restart policy. Do not blindly auto-upgrade camera firmware on an active system.

## Backup (offline for consistency)

1. Schedule a recording outage and stop the backend cleanly. Allow active segments to finalize (up to the configured service stop timeout).
2. Back up the **entire** data directory: SQLite DB and any WAL/SHM sidecars, credentials key, media, plus environment/service/TLS configuration in a separately protected inventory.
3. The helper below requires explicit confirmation of the stopped service; it cannot verify that claim.

```bash
python scripts/backup.py /var/lib/sentinel /secure-backups/sentinel-2026-09-28.zip --server-stopped
```

The helper includes a SHA-256 manifest and refuses symlinks or output inside the source. It does not encrypt the archive. It includes the **camera credential decryption key and footage**, so immediately store it on restricted encrypted backup storage. Choose a fresh output filename; do not rely on archive passwords. Backup time and space scale with all recorded footage.

4. Restart the service and verify new live frames and recordings. Retain copies according to policy, with one protected off-host copy. Restrict backup permissions on Windows explicitly with NTFS ACLs.

## Restore

1. Stop the backend. Preserve the current data directory for rollback.
2. Restore a **trusted** backup into an empty staging directory outside the live data path. Never blindly unpack untrusted ZIP files. Validate all manifest hashes; ensure paths stay inside the restore directory.
3. Run SQLite `PRAGMA integrity_check` against the restored database. Confirm the restored `credentials.key` can decrypt every restored camera config before starting capture.
4. Move staging into the configured data location, restore owner/group/0700 directories/0600 sensitive files or equivalent NTFS ACLs. Restore configuration/TLS assets with matching paths.
5. Revoke all restored sessions before startup: with the correct `SENTINEL_DATA`, run a local Python script using `server.store.db()` to `DELETE FROM sessions`. Backup tokens might otherwise become valid again until their original expiry.
6. Start the exact compatible code/dependency version, authenticate, inspect live feeds and play a restored recording. Record a fresh segment. Test on a spare server periodically without simultaneously controlling the same cameras.

Losing `credentials.key` means camera passwords cannot be recovered from encrypted configs. Re-enroll cameras using known credentials rather than replacing the key and expecting old configs to work.

## Password/key rotation

- User password/role: `sentinel-admin username --role viewer` (or intended role); existing sessions for that user are revoked.
- Camera password: change it on the device, remove/re-add the camera with the new password. Existing history keeps the old camera ID.
- Camera encryption key: **no automated rotation utility is supplied**. A safe migration must decrypt all configs with the old key, generate a new key, atomically re-encrypt configs and switch keys, and retain a protected rollback snapshot. Do not overwrite/delete the live key.
- TLS certificates: rotate using your CA automation, reload/restart the TLS terminator, and validate the full chain from browser and Qt.

## Update procedure

1. Review release notes, dependency changes, known vulnerabilities and licensing. Treat AI/codec updates as separate compatibility changes.
2. Stop the service and take a complete backup. Retain the previous source, virtual environment/lock and configuration.
3. Install into a **new** virtual environment. Use a lock generated and audited for the actual OS/CPU/Python target. Linux/Python 3.13 reference locks are included; they are not Windows/ARM lockfiles.
4. Run unit/API tests and actual camera acceptance tests in staging. Run dependency and static scans. Verify browser, Qt and packaged assets.
5. Only then switch the service executable path and restart. Check CPU, memory, frames, recordings, PTZ stop and TLS.
6. If rollback is needed, stop the new version and restore the matched old code + data + key. Never run incompatible schema versions on the same data directory.

Version 0.1 uses idempotent table creation but **does not implement versioned migrations**. Add a migration framework before changing the schema in a commercial release. Use one Uvicorn worker; scaling process count is not a supported upgrade path.

## Crash/disk-full recovery

- Stop capture before maintenance. Confirm the storage is healthy and writable. Free space without deleting the credential key or SQLite file.
- Identify `.avi` staging files left by a crash and `.mp4` files not indexed in `recordings`. Move them into restricted quarantine before deciding whether to recover/discard. Do not remove active staging files from a running worker. The software does not automatically recover or index these artifacts.
- Use FFmpeg manually only on trusted/reviewed media inside an isolated environment; native decoders process untrusted content.
- If the DB references a missing file, playback returns 404. Record the incident and clean stale rows with an approved migration/maintenance script; do not silently treat missing footage as healthy.
- Quota cleanup serializes within the single process. A file can expire while a client is selecting/playing it; download or legally preserve required footage before routine deletion. No legal-hold feature exists.
- A hung native capture driver can require a service restart. Persistently unstable devices need supervised subprocess capture rather than increasing join timeouts indefinitely.

## Suspected compromise

Disconnect external access, preserve a restricted forensic copy, revoke all sessions, rotate Sentinel/camera passwords and applicable VPN/TLS credentials, investigate the host and camera firmware, rebuild from trusted media when necessary, and review notification/legal obligations. Do not assume encrypting camera configs protects against a compromised server process that possesses the key.

## Device credentials after backup/restore

Since 0.2.0 the database contains hashed device credentials. Restoring an old backup can restore old credential validity: revoke/rotate affected device registrations and redeploy their private token files. Back up local agent configuration/token files only to restricted encrypted storage, separately from source archives. Test no-camera/reconnect and startup-stop behavior after OS/driver changes.
