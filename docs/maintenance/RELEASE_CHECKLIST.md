# Release gate

- [ ] Version bumped in `server/__init__.py` and `agent/__init__.py` (the wheel and the browser footer read it from there).
- [ ] Backward-compatible launch paths and stopped-database migration verified.
- [ ] `black --check`, `ruff check` and `mypy` clean; `npm run lint` and `npm test` pass (see [code quality](CODE_QUALITY.md)).
- [ ] Full pytest suite passes on Python 3.11 **and** 3.13 with FFmpeg and PyQt6 present; skips and warnings inspected (`-rs`); coverage floor met.
- [ ] Real browser (`scripts/qa/*_browser_qa.py`): login/logout, cookie-less session, Devices register/status/rotate/revoke/remove, token clearing, Settings, existing tabs, mobile width.
- [ ] Live video in a real browser: `scripts/qa/live_browser_qa.py` against a backend with online cameras (server-side stream tests alone cannot see browser feed-loop bugs).
- [ ] Native desktop: `scripts/qa/qt_smoke.py`; login lifetime, Devices admin visibility, grid/full view, refresh and playback.
- [ ] Synthetic push → authenticated snapshot → motion → finalized FFmpeg recording verified.
- [ ] Live streaming measured with `scripts/qa/streaming_qa.py` against the previous release (direct reference, stream, snapshot); no drift, no decoder errors; stream slots released on close and on TCP reset ([procedure](../guides/PERFORMANCE.md#measuring-your-own-installation)).
- [ ] GPU decode, encoder probe and CUDA AI verified on real NVIDIA/Intel/AMD hardware and a Raspberry Pi; CPU fallback verified on a machine without a GPU.
- [ ] PDF user manual regenerated from the current build with fresh screenshots ([procedure](../manual/README.md)).
- [ ] Real agent process: authenticate before probing, no-camera status, clean SIGTERM, token absent from output/log.
- [ ] Real authorized Windows and Linux webcam: auto discovery, OS privacy, unplug/replug, no-camera status, disabled setting, network loss/reconnect, revoked token stops capture.
- [ ] Task Scheduler sign-in and systemd boot/stop/remove tested on target OS; no orphan capture after forced termination.
- [ ] HTTPS hostname/IP SAN and private/public CA validation verified with final proxy limits.
- [ ] Camera/FPS/device/bandwidth/CPU/disk limits accepted on target hardware; Pi temperature and ARM package availability checked.
- [ ] Current dependency/native/optional AI scans and license review completed.
- [ ] Bandit and other static findings triaged; independent security review scheduled before commercial claims.
- [ ] Wheel contains `server/web/js/*.js` and the agent package; the standalone agent ZIP launches without the backend installed.
- [ ] Archives built with `python scripts/package_release.py` (includes the PDF manual; refuses to run if it is missing).
- [ ] Source archives exclude tokens, keys, databases, logs, real footage, venvs, `node_modules`, caches and private configuration.
- [ ] SHA-256 checksums and exact verification environment recorded; no blanket “zero vulnerabilities” claim.

Unchecked items are release limitations, not tasks to tick off on the strength of synthetic tests. Current evidence: [verification report](VERIFICATION-0.3.0.md).
