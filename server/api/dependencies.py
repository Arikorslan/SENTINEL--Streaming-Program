"""Authentication/authorization and camera lookup dependencies."""

from fastapi import Depends, HTTPException, Request
from .. import security
from ..store import db
from ..engine import load_config


def token_from(request):
    value = request.headers.get("authorization", "")
    return (
        value[7:]
        if value.startswith("Bearer ")
        else request.cookies.get("sentinel_session", "")
    )


def user(request: Request):
    identity = security.identity(token_from(request))
    if not identity:
        raise HTTPException(401, "Login required")
    return identity


def operator(who=Depends(user)):
    if who["role"] not in ("admin", "operator"):
        raise HTTPException(403, "Operator permission required")
    return who


def admin(who=Depends(user)):
    if who["role"] != "admin":
        raise HTTPException(403, "Administrator permission required")
    return who


def get_camera(camera_id):
    with db() as c:
        row = c.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Camera not found")
    return load_config(row)
