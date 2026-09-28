# Automated setup and the Qt login fix — 0.1.2

## Why the desktop crashed

The asynchronous login response callback captured the password QLineEdit and called `password.clear()` after the modal dialog had been destroyed. Holding a Python wrapper does not guarantee its underlying C++ Qt widget still exists.

The fixed client copies the submitted values and clears the password field **before** leaving the live dialog, then sends the request to a `signed_in()` callback that never accesses dialog widgets. The dialog is explicitly scheduled for deletion. Successful login, failed login/retry and cancellation have regression tests. The FFmpeg version startup message is informational and was not the cause of the traceback.

If you retain an old globally installed `sentinel-desktop` executable, it can still launch the wrong environment. Use **the new `start-desktop.bat` / `.sh`** from the updated project, which explicitly selects the project's `.venv`.

## Windows: simplest path

1. Stop existing Sentinel desktop/server processes. Back up your data directory (including `credentials.key`) before upgrading.
2. Extract the new ZIP. For an existing installation, place its updated contents into your existing `sentinel` directory so `setup.bat`, `pyproject.toml`, `desktop` and `server` are siblings. **Do not delete `sentinel-data`, `.sentinel-install.json` or `credentials.key`.** Avoid accidentally creating an extra nested `sentinel/sentinel` folder.
3. Double-click **`setup.bat`**.
4. If compatible Python or FFmpeg is missing, the script asks permission to install it through winget. Approve if desired. winget comes from Microsoft's App Installer; if unavailable, install the prerequisites manually and rerun setup.
5. For a fresh backend, enter a strong admin password twice when prompted. Password input is hidden; no characters appearing while you type is normal. Existing administrator accounts are preserved.
6. When setup succeeds, double-click **`start-server.bat`** and leave its window open.
7. Double-click **`start-desktop.bat`** and sign in with your local administrator credentials, or open **http://127.0.0.1:8000** in a browser. The sandbox preview account is not automatically created on your PC.

The installer does not activate a shell environment globally, change firewall rules, install a Windows service, create a default password or download AI models. Its private environment lives in `.venv`. Repeat installation is supported; it does not reset users or delete recordings.

### PowerShell options

Run from the project directory. Review the script before executing it.

```powershell
# Full local backend + PyQt6 client + ONVIF (default)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1

# Explicitly approve required winget installs without the yes/no prompts
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -InstallSystemDeps

# Backend only
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Profile server

# Desktop client for a separate HTTPS backend; no local admin created
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Profile desktop -ServerUrl "https://your-server:8443"

# Explicit interpreter, data location and port
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Python "C:\Python313\python.exe" -DataDir "D:\Sentinel Data" -Port 8001
```

`setup.bat` forwards the same options, e.g. `setup.bat -Profile server`.

The execution-policy override applies to that launched PowerShell process only. It does not change machine-wide execution policy. It cannot override an enforced corporate Group Policy; obtain an approved/signed script through your administrator rather than weakening organizational policy.

Other options:
- `-SkipSystemDeps`: do not invoke winget; install missing OS prerequisites yourself.
- `-SkipAdmin`: avoid the password prompt (for provisioning/tests). If no admin exists, run `create-admin.bat` before login.
- `-Admin yourname`: username for the first administrator. This does not rename/reset an existing administrator.

The script selects **64-bit Python 3.11–3.13** and uses portable project requirements, not a Linux-only lockfile. It uses `argon2-cffi`, not the unrelated `argon2` package. A broken/unavailable Python wheel can still fail installation; the installer stops and preserves the error instead of claiming success.

FFmpeg installation requests the winget package `Gyan.FFmpeg`. Package availability/network access/policies are outside this script's control. If a new PATH has not propagated, close/reopen the terminal (or sign out/in), then run `check-install.bat`. Recording needs `ffmpeg` with the `libx264` encoder; missing FFmpeg is reported as a warning because non-recording use can still work. Review FFmpeg/codec licensing before redistribution.

## Linux and Raspberry Pi

Use a regular account and let the script use sudo only for apt operations. A Pi should run a supported **64-bit** OS with Python 3.11–3.13. Debian/Ubuntu/Raspberry Pi OS with apt have an automated system dependency path. Other distros require equivalent system packages installed manually.

```bash
# Pi / headless Linux backend
bash setup.sh --profile server --install-system-deps
bash start-server.sh

# Linux graphical desktop: backend and client
bash setup.sh --profile full --install-system-deps
# Run these in separate terminals:
bash start-server.sh
bash start-desktop.sh

# Client only, pointing to a remote backend
bash setup.sh --profile desktop --server-url https://your-server:8443 --install-system-deps
bash start-desktop.sh
```

Options also include `--python /path/to/python`, `--data-dir /path`, `--port 8001`, `--admin name`, `--skip-admin` and `--skip-system-deps`. Run `bash setup.sh --help` for usage. Paths containing spaces are supported when quoted.

The full/desktop profiles install Qt dependencies; the server profile avoids PyQt6 and GUI library installation. Older Linux distributions whose default Python is below 3.11 need a compatible interpreter or OS upgrade; the script does not add unreviewed third-party repositories. ARM64 wheel availability and native camera/display drivers remain target-machine acceptance items.

## Launchers included

| Windows | Linux/Pi | Action |
|---|---|---|
| `setup.bat` → `setup.ps1` | `setup.sh` | Create/update private environment, install selected dependencies, initialize settings/admin, check imports |
| `start-server.bat` | `start-server.sh` | Start one backend worker on loopback, using saved settings |
| `start-desktop.bat` | `start-desktop.sh` | Start the Qt client with the same environment and configured server URL |
| `create-admin.bat [username]` | `create-admin.sh [username]` | Create/reset a user with admin role; prompts for a password |
| `check-install.bat` | `check-install.sh` | Check dependency imports and FFmpeg encoder availability |

No separate `.ps1` launchers are needed: `.bat` launchers work from PowerShell as `./start-server.bat` as well as from Explorer/CMD. The helpers invoke Python modules (`-m uvicorn`, `-m desktop.main`, `-m server.cli`), not `server/app.py` or another package-internal file, avoiding the relative-import error.

## Settings, preservation and upgrades

Installer settings are saved in **`.sentinel-install.json`** in the project root: profile, absolute data directory, local port and desktop backend URL. It contains no password. Back it up with your deployment configuration. Existing explicitly supplied `SENTINEL_*` environment variables take precedence over launcher defaults; clear accidental old variables or set them consistently.

By default, data stays in the existing `sentinel-data` folder. Before backend initialization on an existing database, setup creates a protected **database/key-only** snapshot under:

```
<data directory>/setup-backups/<timestamp-and-id>/
```

These snapshots contain the credential decryption key and are sensitive. They **do not include video or replace a complete offline backup**. They are not automatically pruned; include them in your retention/storage policy. POSIX modes are restricted; set proper NTFS ACLs on Windows. A database with existing cameras but a missing `credentials.key` stops setup instead of generating a new incompatible key.

Always stop the backend before installing/upgrading, even though SQLite's backup API is used for the metadata snapshot. Do not run different program versions against the same data. If `.venv` uses an unsupported Python version, rename/delete **only `.venv`** and rerun setup; never delete the data directory/key to solve an environment issue. If you move the installation or data, review the saved absolute data path and rerun setup with the intended data-directory option.

## Local versus remote access

The generated launchers deliberately bind the backend to **127.0.0.1**, set loopback HTTP development defaults and do not expose it to your LAN/internet. This is safe for trying the application on the same machine but **is not remote-access deployment**.

For another PC, mobile access or a Pi used as a network server, follow `DEPLOYMENT.md`: private VPN, HTTPS, exact allowed origin, firewall policy and a reviewed service configuration. The desktop accepts plain HTTP only for localhost/loopback. Do not simply change the host to `0.0.0.0` while leaving insecure development cookie/HTTP defaults in place. These scripts do not provision VPN accounts or TLS certificates.

## Verification scope

The Qt crash fix was exercised with real Qt widget destruction and real asynchronous HTTP login on Linux. The shell installer was executed in a fresh virtual environment, including a project path with spaces, admin creation, rerun preservation and server launch. PowerShell syntax was parsed with PowerShell 7.5.4; the `.bat` scripts were reviewed. **End-to-end Windows/winget and Raspberry Pi installation were not run in this workspace.** These are convenience setup scripts, not signed production installers or security certifications.
