# Structure and 0.1.9 → 0.2.0 migration

## Ownership map

```text
sentinel/
  README.md                  entry point and quick start
  setup/start-*              existing compatible OS launchers
  server/
    app.py                   composition/lifecycle only
    runtime.py               shared engine and locks
    middleware.py            request safety/logging
    api/                     endpoint groups + README
    agents/                  push repository/decoder/worker + README
    web/                     real HTML/CSS/JS source files + README
    engine.py, store.py, ...  stable core module paths
  desktop/                   Qt shell/live/settings/devices + README
  agent/                     independent Python client + README
    config.py                JSON/INI and local token policy
    capture.py               isolated detection/capture child
    transport.py             authenticated outbound HTTPS
    main.py                  lifecycle/reconnect/logs
    scripts/, services/      explicit manual/optional startup
  scripts/                   backend install/backup helpers + README
  deploy/                    backend service/TLS/container templates + README
  tests/                     regression suites + README
  docs/
    guides/                  task-oriented operator instructions
    reference/               architecture/security/settings/licensing
    maintenance/             upgrade/backup/release/verification
    archive/0.1.9/            clearly historical reports/screenshots
    reports/0.2.0/           current execution outputs
```

### Why this boundary

Route groups are no longer one large `server/app.py`; frontend code is no longer hidden inside HTML comment markers. Existing core import paths stay stable to avoid breaking scripts/tests and data handling unnecessarily. The agent is intentionally independent of backend/UI dependencies. New behavior belongs in the responsible component, with a nearby README and focused tests—not another growing universal module.

## Upgrade procedure

1. Stop the old backend and clients. Back up the **entire data directory**, credentials.key, settings, deployment environment and TLS configuration; test the backup. Do not rename or replace the data key.
2. Extract 0.2.0 into a **fresh source folder**, not on top of old source. Preserve the original data folder separately and point the new installation to the same `SENTINEL_DATA` absolute path. If you used a relative/default data directory, migrate/copy it while stopped or use an explicit absolute path first.
3. Run the existing root setup script/profile to refresh the venv/package. Root launch commands and `server.app:app` still work. Remove stale `server/index.html` if manually overlaying; current assets live only in `server/web/`.
4. Start the backend. Existing session migrations remain; a new `devices` table is added. Existing users/cameras/media remain. Check health, login, camera list, settings, approvals and recording playback before adding agents.
5. Update the HTTPS proxy's **scoped** frame-body limit (see `deploy/Caddyfile.example`). Do not make all JSON endpoints accept large uploads.
6. Enroll each authorized device in Devices. Install its own lightweight agent and one-time token locally. Start manually and confirm live view/status/recording before explicitly setting up Task Scheduler/systemd.
7. Record the installed commit/archive hash, Python/OpenCV/FFmpeg versions and hardware acceptance result.

## Rollback

Stop all agents and the backend first. Restore the matched **pre-upgrade data backup and old code/environment**, not only the code. Old versions do not understand `kind=agent` camera configurations. Never allow old/new backends to operate simultaneously on the same database/media. Device tokens present in a restored backup may become valid again; revoke/rotate credentials after recovery as appropriate.

## Development routine

Follow `tests/README.md`; run the full suite after touching shared runtime/dependencies. Keep frontend security policy and package-data declarations synchronized with asset changes. Test a built wheel and the separate agent ZIP, not just an editable checkout. Use an isolated dataset for synthetic media tests and never include real footage/credentials in deliverables.
