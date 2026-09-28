# Backend/desktop installation and maintenance tooling

`manage.py` is the shared implementation used by the existing root `.bat`, `.ps1` and `.sh` wrappers. Preserve those entry points and correctly quote paths containing spaces (including Windows user names). Profile-specific setup, dependency checks, backend/desktop launch and admin bootstrap belong here—not in GUI code or the device agent.

`backup.py` produces a manifest-bearing offline data backup after explicit stopped-server confirmation. Backups contain secrets and footage; use protected encrypted storage. It cannot itself prove the backend is stopped.

The independent client uses `agent/scripts/`; do not point its lightweight setup at the root backend requirements file. Setup should not silently install startup services/tasks or start webcam capture. The optional startup operations are explicit owner actions.

Run installer, launcher, backup and spaced-path regression tests before release. Keep OS shell wrappers small; centralize cross-platform behavior in Python. See [automated setup](../docs/guides/AUTOMATED_SETUP.md) and [maintenance](../docs/maintenance/MAINTENANCE.md).
