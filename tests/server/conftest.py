"""Fixtures for backend tests: a fresh database with three seeded users and a stub engine."""

import pytest
from fastapi.testclient import TestClient
from support import PASSWORD

from server import security
from server.runtime import attempts, engine
from server.store import db, initialize


@pytest.fixture
def client(monkeypatch):
    initialize()
    with db() as c:
        for table in [
            "devices",
            "sessions",
            "users",
            "cameras",
            "events",
            "recordings",
            "audit",
            "camera_target_approvals",
        ]:
            c.execute("DELETE FROM " + table)
        for name, role in [("root", "admin"), ("watch", "viewer"), ("operate", "operator")]:
            c.execute(
                "INSERT INTO users(username,password,role) VALUES(?,?,?)",
                (name, security.hasher.hash(PASSWORD), role),
            )
    attempts.clear()
    monkeypatch.setattr(engine, "start", lambda: None)
    monkeypatch.setattr(engine, "stop", lambda: None)
    monkeypatch.setattr(engine, "add", lambda *args: None)
    monkeypatch.setattr(engine, "stop_one", lambda *args: None)
    engine.workers.clear()
    from server.app import app

    with TestClient(app) as c:
        yield c
