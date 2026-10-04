import json
import time

import pytest
from support import H, login

from server import security
from server.runtime import engine
from server.store import db, initialize


def test_auth_required(client):
    for path in [
        "/api/me",
        "/api/cameras",
        "/api/events",
        "/api/recordings",
        "/api/audit",
        "/api/recordings/x/video",
    ]:
        assert client.get(path).status_code == 401


def test_login_logout_headers(client):
    token = login(client)
    assert client.get("/api/me").json()["role"] == "admin"
    assert client.get("/").headers["x-frame-options"] == "DENY"
    assert "frame-ancestors" in client.get("/").headers["content-security-policy"]
    with db() as c:
        assert c.execute("SELECT token FROM sessions").fetchone()[0] != token
    assert client.post("/api/logout", headers=H).status_code == 200
    assert client.get("/api/me", headers={"Authorization": "Bearer " + token}).status_code == 401


def test_csrf_origin_and_size(client):
    assert client.post("/api/login", json={"username": "x", "password": "y"}).status_code == 403
    assert (
        client.post("/api/login", headers={**H, "Origin": "https://evil.test"}, json={}).status_code
        == 403
    )
    assert client.post("/api/login", headers=H, content=b"x" * 17000).status_code == 413


def test_viewer_permissions(client):
    login(client, "watch")
    assert client.get("/api/cameras").status_code == 200
    assert client.get("/api/audit").status_code == 403
    assert (
        client.post(
            "/api/cameras", headers=H, json={"name": "a", "host": "192.168.1.2"}
        ).status_code
        == 403
    )
    assert client.post("/api/cameras/x/ptz", headers=H, json={}).status_code == 403
    assert (
        client.patch("/api/cameras/x/features", headers=H, json={"motion": False}).status_code
        == 403
    )


def test_crud_and_secrets(client):
    login(client)
    result = client.post(
        "/api/cameras",
        headers=H,
        json={
            "name": "Front",
            "host": "192.168.1.64",
            "username": "admin",
            "password": "camera-secret",
        },
    )
    assert result.status_code == 201
    cid = result.json()["id"]
    listing = client.get("/api/cameras")
    assert "camera-secret" not in listing.text
    assert "username" not in listing.json()[0]
    with db() as c:
        raw = c.execute("SELECT config FROM cameras").fetchone()[0]
        assert "camera-secret" not in raw
        assert json.loads(security.decrypt(raw))["password"] == "camera-secret"
    assert (
        client.patch(
            "/api/cameras/" + cid + "/features", headers=H, json={"recording": True}
        ).status_code
        == 200
    )
    for bad in [{"host": "127.0.0.1"}, {"recording": "yes"}]:
        assert (
            client.patch("/api/cameras/" + cid + "/features", headers=H, json=bad).status_code
            == 422
        )
    assert client.delete("/api/cameras/" + cid, headers=H).status_code == 200
    assert client.get("/api/cameras").json() == []


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "169.254.169.254", "8.8.8.8", "localhost", "camera.example", "224.0.0.1", "::1"],
)
def test_ssrf(client, host):
    login(client)
    assert client.post(
        "/api/cameras", headers=H, json={"name": "bad", "host": host}
    ).status_code == (409 if host in ("8.8.8.8", "camera.example") else 422)


def test_ptz_limits(client):
    login(client)
    for command in [{"x": 2}, {"duration": 99}]:
        assert client.post("/api/cameras/x/ptz", headers=H, json=command).status_code == 422


def test_expiry(client):
    token = login(client)
    with db() as c:
        c.execute("UPDATE sessions SET expires=?", (time.time() - 1,))
    assert client.get("/api/me", headers={"Authorization": "Bearer " + token}).status_code == 401


def test_rate_limit(client):
    for i in range(10):
        assert (
            client.post(
                "/api/login", headers=H, json={"username": "x", "password": "wrong"}
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/login", headers=H, json={"username": "x", "password": "wrong"}
        ).status_code
        == 429
    )


def test_assets(client):
    assert "function api" in client.get("/assets/js/core.js").text
    assert client.get("/assets/app.css").headers["content-type"].startswith("text/css")
    assert client.get("/assets/credentials.key").status_code == 404


def test_snapshot_and_range(client):
    from server.config import MEDIA

    class FakeWorker:
        viewed = False

        def mark_viewed(self):
            self.viewed = True

        def snapshot(self):
            return b"jpeg-test"

    engine.workers["test"] = FakeWorker()
    login(client)
    assert client.get("/api/cameras/test/snapshot").content == b"jpeg-test"
    assert engine.workers["test"].viewed  # a viewer switches the worker to the live rate
    assert client.get("/api/cameras/missing/snapshot").status_code == 404
    path = MEDIA / "range-test.mp4"
    path.write_bytes(b"0123456789")
    with db() as c:
        c.execute(
            "INSERT INTO recordings VALUES(?,?,?,?,?)", ("test", "test", path.name, time.time(), 10)
        )
    r = client.get("/api/recordings/test/video", headers={"Range": "bytes=2-5"})
    assert r.status_code == 206 and r.content == b"2345"
    path.unlink()


def test_session_inventory_and_revocation(client):
    first = login(client)
    second = login(client)
    auth = {**H, "Authorization": "Bearer " + second}
    rows = client.get("/api/sessions", headers=auth).json()
    assert len(rows) == 2 and sum(r["is_current"] for r in rows) == 1
    assert all("token" not in r and "password" not in r for r in rows)
    assert all(r["created"] and r["last_seen"] and r["expires"] for r in rows)
    old = next(r for r in rows if not r["is_current"])
    assert client.delete("/api/sessions/" + old["session_id"], headers=auth).status_code == 200
    assert client.get("/api/me", headers={"Authorization": "Bearer " + first}).status_code == 401
    assert client.get("/api/me", headers=auth).status_code == 200


def test_session_access_boundaries(client):
    root = login(client)
    admin_rows = client.get("/api/sessions", headers={"Authorization": "Bearer " + root}).json()
    watch = login(client, "watch")
    auth = {**H, "Authorization": "Bearer " + watch}
    rows = client.get("/api/sessions", headers=auth).json()
    assert len(rows) == 1 and rows[0]["username"] == "watch"
    assert client.get("/api/sessions?all_users=true", headers=auth).status_code == 403
    assert client.get("/api/logs", headers=auth).status_code == 403
    assert (
        client.delete("/api/sessions/" + admin_rows[0]["session_id"], headers=auth).status_code
        == 404
    )
    admin_auth = {**H, "Authorization": "Bearer " + root}
    assert len(client.get("/api/sessions?all_users=true", headers=admin_auth).json()) == 2
    assert (
        client.delete("/api/sessions/" + rows[0]["session_id"], headers=admin_auth).status_code
        == 200
    )
    assert client.get("/api/me", headers=auth).status_code == 401


def test_revoke_others_preserves_current(client):
    first = login(client)
    second = login(client)
    auth = {**H, "Authorization": "Bearer " + second}
    r = client.post("/api/sessions/revoke-others", headers=auth)
    assert r.status_code == 200 and r.json()["revoked"] == 1
    assert client.get("/api/me", headers={"Authorization": "Bearer " + first}).status_code == 401
    assert client.get("/api/me", headers=auth).status_code == 200


def test_session_cap(client):
    with db() as c:
        uid = c.execute("SELECT id FROM users WHERE username='root'").fetchone()[0]
    tokens = [security.session(uid) for _ in range(11)]
    assert security.identity(tokens[0]) is None
    assert security.identity(tokens[-1])["username"] == "root"
    with db() as c:
        assert (
            c.execute("SELECT count(*) FROM sessions WHERE user_id=?", (uid,)).fetchone()[0] == 10
        )


def test_structured_logs_redact_secrets(client):
    from server.config import DATA
    from server.logging_setup import recent_logs

    token = login(client)
    assert client.get("/api/logs").status_code == 200
    assert client.get("/api/me").headers.get("x-request-id")
    path = DATA / "logs" / "application.jsonl"
    assert path.is_file()
    text = path.read_text()
    assert token not in text and "correct-long-password" not in text
    assert any(r["event"] == "http_request" for r in recent_logs())
    assert any(r["event"] == "audit" and r.get("action") == "login" for r in recent_logs())


def test_session_migration_preserves_legacy_token(client):
    # Rebuild only the temporary test session table as the old 0.1.0 schema.
    with db() as c:
        uid = c.execute("SELECT id FROM users WHERE username='root'").fetchone()[0]
        c.execute("DROP TABLE sessions")
        c.execute(
            "CREATE TABLE sessions(token TEXT PRIMARY KEY,user_id INTEGER,expires REAL NOT NULL)"
        )
        c.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (security.digest("legacy-test-token"), uid, time.time() + 1000),
        )
    initialize()
    assert security.identity("legacy-test-token")["username"] == "root"
    with db() as c:
        assert c.execute("SELECT session_id FROM sessions").fetchone()[0]
    initialize()  # migration remains idempotent


def test_rtsp_url_enrollment_and_secret_redaction(client):
    login(client)
    url = "rtsp://viewer:private%40password@192.168.1.64:8554/live?token=private-query"
    r = client.post("/api/cameras", headers=H, json={"name": "RTSP link", "rtsp_url": url})
    assert r.status_code == 201
    with db() as c:
        encrypted = c.execute(
            "SELECT config FROM cameras WHERE id=?", (r.json()["id"],)
        ).fetchone()[0]
    data = json.loads(security.decrypt(encrypted))
    assert data["host"] == "192.168.1.64" and data["port"] == 8554
    assert data["password"] == "private@password"
    assert "rtsp_url" not in data
    listing = client.get("/api/cameras")
    assert "private" not in listing.text and "viewer" not in listing.text
    assert "path" not in listing.json()[0]
    logs = client.get("/api/logs").text
    assert "private" not in logs and url not in logs


def test_rtsp_error_does_not_echo_credentials(client):
    login(client)
    url = "rtsp://user:do-not-reflect-this@127.0.0.1/private-query"
    r = client.post("/api/cameras", headers=H, json={"name": "Invalid", "rtsp_url": url})
    assert r.status_code == 422
    assert "do-not-reflect-this" not in r.text and url not in r.text
    assert "input" not in r.json()["detail"][0]
    assert "not permitted" in r.json()["detail"]
