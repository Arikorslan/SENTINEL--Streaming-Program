import sqlite3
from pathlib import Path

import pytest

from scripts import manage


@pytest.fixture
def install_root(tmp_path, monkeypatch):
    root = tmp_path / "Sentinel folder with spaces"
    root.mkdir()
    monkeypatch.setattr(manage, "ROOT", root)
    monkeypatch.setattr(manage, "CONFIG", root / ".sentinel-install.json")
    for name in [
        "SENTINEL_DATA",
        "SENTINEL_ORIGINS",
        "SENTINEL_COOKIE_SECURE",
        "SENTINEL_SERVER_URL",
    ]:
        monkeypatch.delenv(name, raising=False)
    return root


def test_config_and_local_defaults(install_root):
    settings = manage.load_settings()
    assert settings["port"] == 8000
    assert settings["data_dir"] == str(install_root / "sentinel-data")
    manage.save_settings(settings)
    assert manage.load_settings() == settings
    assert "password" not in manage.CONFIG.read_text()
    env = manage.environment(settings)
    assert env["SENTINEL_COOKIE_SECURE"] == "0"
    assert env["SENTINEL_ORIGINS"] == "http://127.0.0.1:8000"


def test_existing_external_settings_preserved(install_root, monkeypatch):
    monkeypatch.setenv("SENTINEL_DATA", "/external/data")
    monkeypatch.setenv("SENTINEL_COOKIE_SECURE", "1")
    monkeypatch.setenv("SENTINEL_ORIGINS", "https://secure.example")
    env = manage.environment(manage.load_settings())
    assert env["SENTINEL_DATA"] == "/external/data"
    assert env["SENTINEL_COOKIE_SECURE"] == "1"
    assert env["SENTINEL_ORIGINS"] == "https://secure.example"


def test_admin_detection_and_metadata_backup(install_root):
    data = install_root / "data"
    data.mkdir()
    assert not manage.admin_exists(data)
    source = data / "sentinel.sqlite3"
    with sqlite3.connect(source) as c:
        c.execute(
            "CREATE TABLE users(id INTEGER PRIMARY KEY,username TEXT,password TEXT,role TEXT)"
        )
        c.execute("INSERT INTO users VALUES(1,'admin','hashed-value','admin')")
    (data / "credentials.key").write_bytes(b"test-key-not-for-production")
    assert manage.admin_exists(data)
    backup = manage.database_backup(data)
    assert (backup / "credentials.key").read_bytes() == (data / "credentials.key").read_bytes()
    with sqlite3.connect(backup / "sentinel.sqlite3") as c:
        assert c.execute("SELECT username FROM users").fetchone()[0] == "admin"
    assert source.exists()


def test_desktop_only_init_does_not_create_backend(install_root):
    from argparse import Namespace

    args = Namespace(
        profile="desktop",
        port=None,
        data_dir=None,
        server_url="https://camera-server.example",
        admin="admin",
        skip_admin=False,
    )
    manage.initialize(args)
    settings = manage.load_settings()
    assert settings["profile"] == "desktop"
    assert settings["server_url"] == "https://camera-server.example"
    assert not Path(settings["data_dir"]).exists()


def test_reject_remote_plain_http(install_root):
    from argparse import Namespace

    args = Namespace(
        profile="desktop",
        port=None,
        data_dir=None,
        server_url="http://192.168.1.10:8000",
        admin="admin",
        skip_admin=True,
    )
    with pytest.raises(ValueError, match="HTTPS"):
        manage.initialize(args)
    assert not manage.CONFIG.exists()


def test_refuse_missing_key_for_existing_cameras(install_root):
    data = install_root / "data"
    data.mkdir()
    with sqlite3.connect(data / "sentinel.sqlite3") as db:
        db.execute("CREATE TABLE cameras(id TEXT,config TEXT)")
        db.execute("INSERT INTO cameras VALUES('one','encrypted-camera-config')")
    with pytest.raises(RuntimeError, match="credentials.key"):
        manage.database_backup(data)
    assert not (data / "credentials.key").exists()


@pytest.mark.parametrize("returncode", [0, 1, 7])
def test_windows_launcher_keeps_spaced_arguments_and_exit_status(
    install_root, monkeypatch, returncode
):
    from types import SimpleNamespace

    executable = r"C:\Users\JOHN SMITH\Sentinel App\.venv\Scripts\python.exe"
    command = [executable, "-m", "uvicorn", "server.app:app", "--port", "8000"]
    env = {"SENTINEL_DATA": r"C:\Users\JOHN SMITH\Camera Data"}
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(manage.subprocess, "run", run)
    with pytest.raises(SystemExit) as error:
        manage.launch_windows(command, env)
    assert error.value.code == returncode
    assert calls == [(command, {"cwd": install_root, "env": env, "shell": False, "check": False})]


def test_windows_launcher_interrupt(install_root, monkeypatch):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(manage.subprocess, "run", interrupted)
    with pytest.raises(SystemExit) as error:
        manage.launch_windows(["python", "-m", "uvicorn"], {})
    assert error.value.code == 130
