"""Authentication/authorization and camera lookup dependencies."""

from typing import Any

from fastapi import Depends, HTTPException, Request

from .. import security
from ..engine import load_config
from ..store import db


def token_from(request: Request) -> str:
    value = request.headers.get("authorization", "")
    return value[7:] if value.startswith("Bearer ") else request.cookies.get("sentinel_session", "")


def user(request: Request) -> dict[str, Any]:
    identity = security.identity(token_from(request))
    if not identity:
        raise HTTPException(401, "Login required")
    return identity


def operator(who: dict[str, Any] = Depends(user)) -> dict[str, Any]:
    if who["role"] not in ("admin", "operator"):
        raise HTTPException(403, "Operator permission required")
    return who


def admin(who: dict[str, Any] = Depends(user)) -> dict[str, Any]:
    if who["role"] != "admin":
        raise HTTPException(403, "Administrator permission required")
    return who


def get_camera(camera_id: str) -> dict[str, Any]:
    with db() as c:
        row = c.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Camera not found")
    return load_config(row)
