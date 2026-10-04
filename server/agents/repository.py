"""Device credentials are distinct from user sessions and stored only as hashes."""

import secrets
import time
import uuid
from typing import Any

from ..security import digest
from ..store import db

MAX_DEVICES = 128


def authenticate(authorization: str) -> dict[str, Any] | None:
    if not authorization.startswith("Bearer "):
        return None
    token = authorization[7:]
    if not 32 <= len(token) <= 128:
        return None
    with db() as c:
        row = c.execute(
            "SELECT * FROM devices WHERE token_hash=? AND enabled=1", (digest(token),)
        ).fetchone()
    return dict(row) if row else None


def provision(name: str) -> dict[str, str]:
    token = secrets.token_urlsafe(32)
    device_id = uuid.uuid4().hex
    with db() as c:
        if c.execute("SELECT count(*) FROM devices").fetchone()[0] >= MAX_DEVICES:
            raise ValueError("Device limit reached; remove unused registrations")
        c.execute(
            "INSERT INTO devices(id,name,token_hash,created) VALUES(?,?,?,?)",
            (device_id, name, digest(token), time.time()),
        )
    return {"id": device_id, "name": name, "token": token}


def public_devices() -> list[dict[str, Any]]:
    with db() as c:
        rows = c.execute(
            "SELECT id,name,enabled,created,last_seen,last_frame,status,camera_index,camera_id FROM"
            " devices ORDER BY name"
        ).fetchall()
    now = time.time()
    result = []
    for row in rows:
        value = dict(row)
        value["connection"] = (
            "revoked"
            if not value["enabled"]
            else "offline" if now - value["last_seen"] > 90 else "connected"
        )
        result.append(value)
    return result
