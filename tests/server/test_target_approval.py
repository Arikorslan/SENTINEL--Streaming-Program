import socket

import pytest
from support import H, login

from server import target_policy as policy
from server.store import db, initialize


def test_approval_persistence_port_scope_and_forget(client):
    login(client)
    data = {"name": "Public", "host": "8.8.8.8", "port": 8554}
    assert client.post("/api/camera-targets/check", headers=H, json=data).json()[
        "approval_required"
    ]
    assert client.post("/api/cameras", headers=H, json=data).status_code == 409
    payload = {"target": "8.8.8.8", "port": 8554, "confirmed": True}
    for _ in range(2):
        assert (
            client.post("/api/camera-targets/approve", headers=H, json=payload).status_code == 200
        )
    initialize()
    rows = client.get("/api/camera-targets").json()["saved"]
    assert len(rows) == 1
    assert not client.post("/api/camera-targets/check", headers=H, json=data).json()[
        "approval_required"
    ]
    assert client.post("/api/camera-targets/check", headers=H, json={**data, "port": 554}).json()[
        "approval_required"
    ]
    assert client.post("/api/cameras", headers=H, json=data).status_code == 201
    assert client.delete("/api/camera-targets/" + rows[0]["id"], headers=H).status_code == 200
    assert len(client.get("/api/cameras").json()) == 1
    assert client.post("/api/cameras", headers=H, json=data).status_code == 409


@pytest.mark.parametrize(
    "target",
    [
        "127.0.0.1",
        "169.254.169.254",
        "100.100.100.200",
        "168.63.129.16",
        "::1",
        "0.0.0.0",
        "224.0.0.1",
        "localhost",
        "[::1]",
        "*.example.com",
        "fd00:ec2::254",
        "::ffff:127.0.0.1",
    ],
)
def test_cannot_approve_unsafe(client, target):
    login(client)
    assert (
        client.post(
            "/api/camera-targets/approve", headers=H, json={"target": target, "confirmed": True}
        ).status_code
        == 422
    )
    assert client.get("/api/camera-targets").json()["saved"] == []


@pytest.mark.parametrize("role", ["watch", "operate"])
def test_only_admin(client, role):
    login(client, role)
    for path, data in [
        ("check", {"name": "Test", "host": "8.8.8.8"}),
        ("approve", {"target": "8.8.8.8", "confirmed": True}),
    ]:
        assert client.post("/api/camera-targets/" + path, headers=H, json=data).status_code == 403
    assert client.get("/api/camera-targets").status_code == 403
    assert client.delete("/api/camera-targets/id", headers=H).status_code == 403


def test_csrf_and_explicit_confirmation(client):
    login(client)
    assert (
        client.post(
            "/api/camera-targets/approve", json={"target": "8.8.8.8", "confirmed": True}
        ).status_code
        == 403
    )
    for extra in ({}, {"confirmed": False}):
        assert (
            client.post(
                "/api/camera-targets/approve", headers=H, json={"target": "8.8.8.8", **extra}
            ).status_code
            == 422
        )


def test_dns_pin_revalidation_and_no_secret_disclosure(client, monkeypatch):
    login(client)
    answers = ["8.8.8.8"]
    monkeypatch.setattr(
        policy.socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 554)) for ip in answers],
    )
    data = {
        "name": "Cloud",
        "rtsp_url": "rtsp://alice:secret-password@CAMERA.EXAMPLE.:8554/live?token=private-token",
    }
    r = client.post("/api/camera-targets/check", headers=H, json=data)
    assert r.json() == {
        "target": "camera.example",
        "port": 8554,
        "kind": "hostname",
        "approval_required": True,
    }
    assert "secret-password" not in r.text and "private-token" not in r.text
    assert client.get("/api/camera-targets").json()["saved"] == []
    assert (
        client.post(
            "/api/camera-targets/approve",
            headers=H,
            json={"target": "camera.example", "port": 8554, "confirmed": True},
        ).status_code
        == 200
    )
    answers.append("127.0.0.1")
    assert client.post("/api/cameras", headers=H, json=data).status_code == 422
    answers.pop()
    assert client.post("/api/cameras", headers=H, json=data).status_code == 201
    import json

    from server import security

    with db() as c:
        camera = json.loads(security.decrypt(c.execute("SELECT config FROM cameras").fetchone()[0]))
    assert camera["host"] == "8.8.8.8"
    for path in ("/api/audit", "/api/camera-targets"):
        text = client.get(path).text
        assert "private-token" not in text and "secret-password" not in text
