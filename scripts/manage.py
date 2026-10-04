"""Installer/launcher helper. No passwords in config files or command-line arguments."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".sentinel-install.json"


def load_settings() -> dict[str, Any]:
    if CONFIG.exists():
        value = json.loads(CONFIG.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("version") != 1:
            raise ValueError("Unsupported installer configuration; preserve it and review manually")
        return value
    return {
        "version": 1,
        "profile": "full",
        "data_dir": str(ROOT / "sentinel-data"),
        "port": 8000,
        "server_url": "http://127.0.0.1:8000",
    }


def save_settings(settings: dict[str, Any]) -> None:
    temporary = CONFIG.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    temporary.chmod(0o600)
    temporary.replace(CONFIG)


def environment(settings: dict[str, Any]) -> dict[str, str]:
    env = os.environ.copy()
    # Explicit caller settings win, allowing a separately reviewed HTTPS deployment.
    env.setdefault("SENTINEL_DATA", settings["data_dir"])
    env.setdefault("SENTINEL_COOKIE_SECURE", "0")
    env.setdefault("SENTINEL_ORIGINS", "http://127.0.0.1:" + str(settings["port"]))
    env.setdefault("SENTINEL_SERVER_URL", settings["server_url"])
    env.setdefault("SENTINEL_PORT", str(settings["port"]))
    env["PYTHONUNBUFFERED"] = "1"
    return env


def admin_exists(data_dir: str | Path) -> bool:
    path = Path(data_dir) / "sentinel.sqlite3"
    if not path.exists():
        return False
    with sqlite3.connect(path) as db:
        table = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()
        return bool(
            table and db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone()
        )


def database_backup(data_dir: str | Path) -> Path | None:
    """Pre-migration metadata/key snapshot, not a complete footage backup."""
    directory = Path(data_dir)
    source = directory / "sentinel.sqlite3"
    if not source.exists():
        return None
    if not (directory / "credentials.key").exists():
        with sqlite3.connect(source) as db:
            has_cameras = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='cameras'"
            ).fetchone()
            if has_cameras and db.execute("SELECT 1 FROM cameras LIMIT 1").fetchone():
                raise RuntimeError(
                    "Existing cameras require the missing credentials.key. Restore the original key"
                    " before setup; do not generate a replacement."
                )
    from uuid import uuid4

    backup_dir = (
        directory
        / "setup-backups"
        / (datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])
    )
    backup_dir.mkdir(mode=0o700, parents=True)
    backup = backup_dir / "sentinel.sqlite3"
    with sqlite3.connect(source) as origin, sqlite3.connect(backup) as target:
        origin.backup(target)
    backup.chmod(0o600)
    key = directory / "credentials.key"
    if key.exists():
        shutil.copy2(key, backup_dir / key.name)
        (backup_dir / key.name).chmod(0o600)
    print("Protected pre-update database/key snapshot:", backup_dir)
    print("This snapshot excludes footage. Stop the backend before installation/upgrades.")
    return backup_dir


def initialize(args: argparse.Namespace) -> None:
    settings = load_settings()
    if args.profile:
        settings["profile"] = args.profile
    if args.port is not None:
        if not 1024 <= args.port <= 65535:
            raise ValueError("Port must be between 1024 and 65535")
        old_local_url = "http://127.0.0.1:" + str(settings["port"])
        settings["port"] = args.port
        if settings["server_url"] == old_local_url:
            settings["server_url"] = "http://127.0.0.1:" + str(args.port)
    if args.data_dir:
        settings["data_dir"] = str(Path(args.data_dir).expanduser().resolve())
    if args.server_url:
        from urllib.parse import urlsplit

        url = urlsplit(args.server_url)
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username
            or url.password
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or (url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"))
        ):
            raise ValueError("Use an HTTPS backend URL, or loopback HTTP for local development")
        settings["server_url"] = args.server_url.rstrip("/")
    env = environment(settings)
    settings["data_dir"] = str(Path(env["SENTINEL_DATA"]).expanduser().resolve())
    env["SENTINEL_DATA"] = settings["data_dir"]
    save_settings(settings)
    if settings["profile"] != "desktop":
        database_backup(settings["data_dir"])
        subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from server.store import initialize; from server.security import cipher;"
                    " initialize(); cipher()"
                ),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        if not admin_exists(settings["data_dir"]):
            if args.skip_admin:
                print(
                    "WARNING: No administrator exists. Run the create-admin launcher before"
                    " signing in."
                )
            else:
                print("Create your administrator. Password entry is hidden; minimum 12 characters.")
                subprocess.run(  # noqa: S603 - fixed argument list, no shell
                    [sys.executable, "-m", "server.cli", args.admin], cwd=ROOT, env=env, check=True
                )
        else:
            print("Existing administrator preserved; passwords and sessions were not reset.")
    print("Installation configured:", CONFIG)
    print("Backend URL:", settings["server_url"])
    print("Data directory:", settings["data_dir"])
    print("Ready. Use start-server then start-desktop (or open the local URL in a browser).")


def doctor() -> None:
    import importlib

    settings = load_settings()
    checks = ["fastapi", "uvicorn", "cryptography", "argon2", "cv2", "httpx"]
    if settings["profile"] in ("server", "full"):
        checks.append("onvif")
    if settings["profile"] in ("desktop", "full"):
        checks.extend(["PyQt6.QtWidgets", "PyQt6.QtMultimedia"])
    failed = []
    for name in checks:
        try:
            importlib.import_module(name)
            print("OK:", name)
        except Exception as exc:  # noqa: BLE001 - report any import failure to the user
            failed.append(name)
            print("FAILED:", name, type(exc).__name__, str(exc))
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            [ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30
        )
        if result.returncode or "libx264" not in result.stdout:
            print("WARNING: FFmpeg is present but libx264 was not found; recording will not work.")
        else:
            print("OK: FFmpeg with libx264")
    elif settings["profile"] != "desktop":
        print("WARNING: FFmpeg not found. Viewing can work, but recording needs FFmpeg on PATH.")
    if failed:
        raise RuntimeError("Dependency checks failed: " + ", ".join(failed))
    print("Dependency imports passed. Camera, driver and TLS validation are separate checks.")


def launch_windows(command: list[str], env: dict[str, str]) -> NoReturn:
    """Use subprocess Windows argument quoting, and keep the console parent alive."""
    try:
        # Fixed argument list from this script; no shell is involved.
        result = subprocess.run(command, cwd=ROOT, env=env, shell=False, check=False)  # noqa: S603
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    raise SystemExit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--profile", choices=["full", "server", "desktop"])
    init.add_argument("--port", type=int)
    init.add_argument("--data-dir")
    init.add_argument("--server-url")
    init.add_argument("--admin", default="admin")
    init.add_argument("--skip-admin", action="store_true")
    sub.add_parser("doctor")
    sub.add_parser("server")
    sub.add_parser("desktop")
    admin = sub.add_parser("admin")
    admin.add_argument("username", nargs="?", default="admin")
    args = parser.parse_args()
    os.chdir(ROOT)
    # Running this file by path does not otherwise put the project package on sys.path.
    sys.path.insert(0, str(ROOT))
    if args.command == "init":
        initialize(args)
        return
    if args.command == "doctor":
        doctor()
        return
    settings = load_settings()
    env = environment(settings)
    if args.command == "server":
        bind = env.get("SENTINEL_HOST", "127.0.0.1")
        port = int(env["SENTINEL_PORT"])
        database = Path(env["SENTINEL_DATA"]) / "sentinel.sqlite3"
        if database.exists():
            with sqlite3.connect(database) as connection:
                if connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'"
                ).fetchone():
                    row = connection.execute("SELECT value FROM settings WHERE id=1").fetchone()
                    if row:
                        saved = json.loads(row[0])
                        bind = saved.get("listen_host", bind)
                        port = saved.get("listen_port", port)
        import ipaddress

        bind = str(ipaddress.ip_address(bind))
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("Invalid configured backend port")
        print("Starting backend on " + bind + ":" + str(port), flush=True)
        print("Remote access requires a separately configured VPN/HTTPS deployment.", flush=True)
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "server.app:app",
            "--host",
            bind,
            "--port",
            str(port),
            "--workers",
            "1",
            "--no-proxy-headers",
            "--no-access-log",
        ]
    elif args.command == "desktop":
        command = [sys.executable, "-m", "desktop.main"]
    else:
        command = [sys.executable, "-m", "server.cli", args.username]
    # Explicit executable and argument list; never a shell or a package-internal .py file.
    if sys.platform == "win32":
        # Windows CRT exec argument handling can split paths with spaces. subprocess
        # serializes the argv list with Windows quoting and waits for the child.
        launch_windows(command, env)
    else:
        # Replace this process with the same Python interpreter and fixed arguments.
        os.execve(sys.executable, command, env)  # noqa: S606


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print("ERROR:", exc, file=sys.stderr)
        sys.exit(1)
