import shutil
import time

import pytest
from support import H, login

from server import config, settings
from server.store import db


@pytest.fixture(autouse=True)
def restore_settings():
    original = settings.current.model_copy(deep=True)
    yield
    settings.apply(original, startup=True)
    with db() as c:
        c.execute("DELETE FROM settings")


def test_networks_change_and_forbidden_addresses_remain_blocked(client):
    login(client)
    values = {
        **settings.current.model_dump(),
        "camera_networks": ["192.168.30.0/24"],
        "configured_hosts": [],
    }
    assert client.put("/api/settings", headers=H, json=values).status_code == 200
    for host, required in [("192.168.30.10", False), ("192.168.1.10", True)]:
        r = client.post(
            "/api/camera-targets/check", headers=H, json={"name": "Check", "host": host}
        )
        assert r.json()["approval_required"] == required
    values["camera_networks"] = ["127.0.0.0/8"]
    assert client.put("/api/settings", headers=H, json=values).status_code == 200
    assert (
        client.post(
            "/api/cameras", headers=H, json={"name": "blocked", "host": "127.0.0.1"}
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    "change",
    [
        {"camera_networks": ["0.0.0.0/0"]},
        {"camera_networks": ["192.168.1.3/24"]},
        {"configured_hosts": ["*.example.com"]},
        {"allowed_origins": ["https://user:password@example.com"]},
        {"rtsp_transport": "file"},
        {"segment_seconds": 0},
        {"default_motion_threshold": 0},
        {"listen_host": "evil.test"},
        {"default_path": "/live?token=secret"},
        {"ffmpeg_path": "relative.exe"},
    ],
)
def test_advanced_validation(client, change):
    login(client)
    before = settings.snapshot()["values"]
    assert client.put("/api/settings", headers=H, json={**before, **change}).status_code == 422
    assert settings.snapshot()["values"] == before


def test_restart_fields_stage_until_load(client):
    login(client)
    old = set(config.ORIGINS)
    values = {
        **settings.current.model_dump(),
        "rtsp_transport": "udp",
        "allowed_origins": ["https://new.example"],
    }
    result = client.put("/api/settings", headers=H, json=values)
    assert result.status_code == 200
    assert "allowed_origins" in result.json()["restart_pending"]
    assert config.ORIGINS == old
    settings.load()
    assert config.ORIGINS == {"https://new.example"}
    assert settings.snapshot()["restart_pending"] == []


@pytest.mark.parametrize("role", ["watch", "operate"])
def test_maintenance_and_diagnostics_admin_only(client, role):
    login(client, role)
    assert client.get("/api/recording-diagnostics").status_code == 403
    assert client.post("/api/recording-self-test", headers=H).status_code == 403
    for kind, phrase in [
        ("logs", "CLEAR LOGS"),
        ("events", "CLEAR ACTIVITY"),
        ("recordings", "DELETE RECORDINGS"),
    ]:
        assert (
            client.post(
                "/api/maintenance/" + kind, headers=H, json={"confirmation": phrase}
            ).status_code
            == 403
        )


def test_clear_activity_and_recordings_are_separate_and_keep_audit(client):
    login(client)
    path = config.MEDIA / "clear-test.mp4"
    path.write_bytes(b"test")
    active = config.MEDIA / "in-progress.avi"
    active.write_bytes(b"incomplete")
    with db() as c:
        c.execute(
            "INSERT INTO events(camera_id,kind,details,created) VALUES(?,?,?,?)",
            ("a", "motion", "test", time.time()),
        )
        c.execute(
            "INSERT INTO recordings VALUES(?,?,?,?,?)",
            ("clear-test", "a", path.name, time.time(), 4),
        )
    assert (
        client.post(
            "/api/maintenance/events", headers=H, json={"confirmation": "wrong"}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/maintenance/events", json={"confirmation": "CLEAR ACTIVITY"}).status_code
        == 403
    )
    assert (
        client.post(
            "/api/maintenance/events", headers=H, json={"confirmation": "CLEAR ACTIVITY"}
        ).json()["deleted"]
        == 1
    )
    assert path.exists() and client.get("/api/events").json() == []
    result = client.post(
        "/api/maintenance/recordings", headers=H, json={"confirmation": "DELETE RECORDINGS"}
    )
    assert result.json()["deleted"] == 1 and result.json()["failed"] == 0
    assert not path.exists() and active.exists()
    actions = [r["action"] for r in client.get("/api/audit").json()]
    assert "maintenance_events" in actions and "maintenance_recordings" in actions
    active.unlink()


def test_clear_logs_removes_backups_and_logging_continues(client):
    from server.logging_setup import event, recent_logs

    login(client)
    event("marker_before_clear")
    backup = config.DATA / "logs" / "application.jsonl.12"
    backup.write_text("old")
    r = client.post("/api/maintenance/logs", headers=H, json={"confirmation": "CLEAR LOGS"})
    assert r.status_code == 200 and not backup.exists()
    assert not any(row["event"] == "marker_before_clear" for row in recent_logs())
    event("marker_after_clear")
    assert any(row["event"] == "marker_after_clear" for row in recent_logs())
    assert any(row["action"] == "maintenance_logs" for row in client.get("/api/audit").json())


def test_missing_ffmpeg_is_actionable(client, monkeypatch):
    import server.recording_tools as tools

    login(client)
    monkeypatch.setattr(tools, "ffmpeg_executable", lambda: None)
    result = client.get("/api/recording-diagnostics").json()
    assert not result["ready"] and not result["libx264"]
    assert "FFmpeg not found" in result["encoder_message"]
    assert not client.post("/api/recording-self-test", headers=H).json()["ok"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_actual_recording_selftest_leaves_no_library_entry(client):
    login(client)
    before = client.get("/api/recordings").json()
    result = client.post("/api/recording-self-test", headers=H).json()
    assert result["ok"], result
    assert client.get("/api/recordings").json() == before
    assert not list(config.MEDIA.glob("recording-check-*"))


def test_older_client_does_not_reset_advanced_preferences(client):
    login(client)
    assert (
        client.put(
            "/api/settings",
            headers=H,
            json={"camera_networks": ["192.168.40.0/24"], "segment_seconds": 15},
        ).status_code
        == 200
    )
    assert client.put("/api/settings", headers=H, json={"quota_gb": 18.0}).status_code == 200
    values = client.get("/api/settings").json()["values"]
    assert values["camera_networks"] == ["192.168.40.0/24"] and values["segment_seconds"] == 15
