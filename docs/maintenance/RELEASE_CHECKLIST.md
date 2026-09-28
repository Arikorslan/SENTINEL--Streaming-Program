# Release gate

- [ ] Backward-compatible launch paths and stopped-database migration verified.
- [ ] Full pytest suite passes; inspect skipped tests and warnings explicitly.
- [ ] Python compile, frontend syntax and browser approval-handler checks pass.
- [ ] Real browser: login/logout, Devices provision/status/rotate/revoke/delete, token clearing, existing tabs.
- [ ] Native desktop: login lifetime, Devices admin visibility, grid/full view, refresh and playback.
- [ ] Synthetic push → authenticated snapshot → motion → finalized FFmpeg recording verified.
- [ ] Real authorized Windows and Linux webcam: auto discovery, OS privacy, unplug/replug, no-camera status, disabled setting, network loss/reconnect, revoked token stops capture.
- [ ] Task Scheduler sign-in and systemd boot/stop/remove tested on target OS; no orphan capture after forced termination.
- [ ] HTTPS hostname/IP SAN and private/public CA validation verified with final proxy limits.
- [ ] Camera/FPS/device/bandwidth/CPU/disk limits accepted on target hardware; Pi temperature and ARM package availability checked.
- [ ] Current dependency/native/optional AI scans and license review completed (old archived audit outputs are not current evidence).
- [ ] Static findings triaged; independent security review scheduled before commercial claims.
- [ ] Wheel contains frontend assets and agent package; standalone ZIP launches without backend installed.
- [ ] Source archives exclude tokens, keys, databases, logs, real footage, venvs, caches and private configuration.
- [ ] SHA-256 checksums and exact verification environment recorded; no blanket “zero vulnerabilities” claim.

Unchecked items are release limitations, not tasks to silently mark complete from synthetic tests. Current evidence lives in [the verification report](VERIFICATION-0.2.0.md).
