import pytest
from support import H, login

from server import config, engine, security, settings
from server.store import db


@pytest.fixture(autouse=True)
def isolated_settings():
    original = settings.current.model_copy()
    yield
    settings.apply(original)
    with db() as c:
        c.execute("DELETE FROM settings")


def test_admin_save_persist_and_defaults(client):
    login(client)
    original = client.get("/api/settings").json()
    values = {
        **original["values"],
        "quota_gb": 12.5,
        "retention_days": 3,
        "session_hours": 2,
        "max_cameras": 12,
        "default_recording": True,
        "default_motion": False,
    }
    r = client.put("/api/settings", headers=H, json=values)
    assert r.status_code == 200 and r.json()["values"] == values
    assert config.MAX_CAMERAS == 12 and engine.QUOTA_GB == 12.5 and engine.RETENTION_DAYS == 3
    assert security.SESSION_TTL == config.SESSION_TTL == 7200
    settings.apply(settings.Settings())
    settings.load()
    assert settings.snapshot()["values"] == values
    defaults = client.get("/api/camera-defaults").json()
    assert {k: defaults[k] for k in ("recording", "motion", "ai")} == {
        "recording": True,
        "motion": False,
        "ai": False,
    }
    assert client.get("/api/me").status_code == 200
    assert any(r["action"] == "settings_update" for r in client.get("/api/audit").json())


@pytest.mark.parametrize("role", ["watch", "operate"])
def test_settings_admin_only(client, role):
    login(client, role)
    assert client.get("/api/settings").status_code == 403
    assert (
        client.put("/api/settings", headers=H, json=settings.current.model_dump()).status_code
        == 403
    )
    assert client.get("/api/camera-defaults").status_code == 403


@pytest.mark.parametrize(
    "change",
    [
        {"max_cameras": 0},
        {"quota_gb": 0},
        {"retention_days": -1},
        {"session_hours": 169},
        {"default_ai": "yes"},
        {"ai_model": "/untrusted.pt"},
        {"max_cameras": 1.5},
    ],
)
def test_settings_validation_atomic(client, change):
    login(client)
    before = client.get("/api/settings").json()["values"]
    assert client.put("/api/settings", headers=H, json={**before, **change}).status_code == 422
    assert client.get("/api/settings").json()["values"] == before


def test_settings_csrf(client):
    login(client)
    assert client.put("/api/settings", json=settings.current.model_dump()).status_code == 403
    assert (
        client.put(
            "/api/settings",
            headers={**H, "Origin": "https://evil.test"},
            json=settings.current.model_dump(),
        ).status_code
        == 403
    )


def test_limit_below_existing_rejected(client):
    login(client)
    for i in range(2):
        assert (
            client.post(
                "/api/cameras", headers=H, json={"name": str(i), "host": "192.168.1.2"}
            ).status_code
            == 201
        )
    result = client.put(
        "/api/settings", headers=H, json={**settings.current.model_dump(), "max_cameras": 1}
    )
    assert result.status_code == 422
    assert len(client.get("/api/cameras").json()) == 2


def test_camera_defaults_apply_only_to_omitted_features(client):
    import json

    login(client)
    values = {
        **settings.current.model_dump(),
        "default_recording": True,
        "default_motion": False,
        "default_ai": True,
    }
    assert client.put("/api/settings", headers=H, json=values).status_code == 200
    for extra in ({}, {"recording": False, "motion": True, "ai": False}):
        result = client.post(
            "/api/cameras", headers=H, json={"name": "Defaults", "host": "192.168.1.2", **extra}
        )
        assert result.status_code == 201
        with db() as c:
            raw = c.execute(
                "SELECT config FROM cameras WHERE id=?", (result.json()["id"],)
            ).fetchone()[0]
        saved = json.loads(security.decrypt(raw))
        for key in ("recording", "motion", "ai"):
            assert saved[key] == extra.get(key, values["default_" + key])
