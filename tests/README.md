# Verification

From the project root, install the `test` extra, then run:

```bash
python -m pytest -q
python -m compileall -q server desktop agent tests
node --check server/web/app.js
node --check server/web/agents.js
node tests/web_approval_check.cjs
node tests/web_agents_check.cjs
```

The fixtures isolate `SENTINEL_DATA` in a temporary directory, seed test-only users and stub external camera startup. Never aim tests at production data. FFmpeg-dependent tests may skip when the executable is absent; inspect the skip report before claiming recording passed. Set `QT_QPA_PLATFORM=offscreen` for supported Linux GUI smoke environments, not normal desktop operation.

- Existing tests cover sessions, cameras, approvals, settings, logs, maintenance, launchers, recordings, network policy and the desktop grid.
- `test_agents.py`: provisioning/scoped credentials, no-camera status, first-frame enrollment, revoke/rotate/delete, body/JPEG/rate bounds, token recheck races, worker behavior and synthetic end-to-end motion/real FFmpeg recording.
- `test_agent_client.py`: equivalent JSON/INI parsing, strict bounds, remote HTTPS policy, token permissions, disabled/no-camera operation, authorization rejection before capture, network-failure cleanup, stuck-process termination/retry and HTTP status handling.
- `web_agents_check.cjs`: immediate credential clearing and stale/logged-out response rejection.
- `web_approval_check.cjs`: executes the real browser camera-form handler in a controlled JavaScript VM.

Fake/synthetic capture tests prove software behavior, not that a particular camera, Windows driver, USB permission set or Raspberry Pi works. Test those separately with owner-authorized equipment. Do not package real tokens, footage, settings or test runtime directories.

CI includes Windows/Linux Python 3.11/3.13 jobs, Node checks and wheel build. Supplied workflow configuration is not proof that those hosted jobs ran. See [current local verification](../docs/maintenance/VERIFICATION-0.2.0.md).
