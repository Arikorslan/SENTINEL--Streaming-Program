import time
from collections import deque
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from .. import config, security
from ..models import Login
from ..store import db
from ..runtime import attempts, login_lock, dummy_hash
from .dependencies import user, admin, token_from

router = APIRouter()


@router.post("/api/login")
def login(data: Login, request: Request, response: Response):
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with login_lock:
        history = attempts.setdefault(address, deque())
        while history and history[0] < now - 60:
            history.popleft()
        if len(history) >= 10:
            raise HTTPException(429, "Too many attempts; wait one minute")
        history.append(now)
        attempts.move_to_end(address)
        while len(attempts) > 4096:
            attempts.popitem(last=False)
    with db() as c:
        row = c.execute(
            "SELECT * FROM users WHERE username=?", (data.username,)
        ).fetchone()
    valid = security.verify(data.password, row["password"] if row else dummy_hash)
    if not row or not valid:
        security.audit("anonymous", "login_failed")
        raise HTTPException(401, "Invalid username or password")
    token = security.session(row["id"], request.headers.get("user-agent", ""), address)
    response.set_cookie(
        "sentinel_session",
        token,
        max_age=config.SESSION_TTL,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    security.audit(row["username"], "login")
    return {
        "token": token,
        "username": row["username"],
        "role": row["role"],
        "expires_in": config.SESSION_TTL,
    }


@router.post("/api/logout")
def logout(request: Request, response: Response, who=Depends(user)):
    with db() as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?",
            (security.digest(token_from(request)),),
        )
    response.delete_cookie(
        "sentinel_session",
        path="/",
        secure=config.COOKIE_SECURE,
        httponly=True,
        samesite="strict",
    )
    security.audit(who["username"], "logout")
    return {"ok": True}


@router.get("/api/me")
def me(who=Depends(user)):
    return who


@router.get("/api/sessions")
def sessions(request: Request, all_users: bool = False, who=Depends(user)):
    if all_users and who["role"] != "admin":
        raise HTTPException(403, "Administrator permission required")
    current_hash = security.digest(token_from(request))
    with db() as c:
        rows = c.execute(
            "SELECT s.session_id,s.created,s.last_seen,s.expires,s.user_agent,s.client_ip,u.username,"
            "(s.token=?) AS is_current FROM sessions s JOIN users u ON u.id=s.user_id "
            "WHERE s.expires>? AND (? OR s.user_id=?) "
            "ORDER BY s.created DESC LIMIT 200",
            (current_hash, time.time(), int(all_users), who["id"]),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/api/sessions/revoke-others")
def revoke_other_sessions(request: Request, who=Depends(user)):
    with db() as c:
        result = c.execute(
            "DELETE FROM sessions WHERE user_id=? AND token<>?",
            (who["id"], security.digest(token_from(request))),
        )
        count = result.rowcount
    security.audit(who["username"], "sessions_revoke_others")
    return {"revoked": count}


@router.delete("/api/sessions/{session_id}")
def revoke_session(session_id: str, who=Depends(user)):
    with db() as c:
        row = c.execute(
            "SELECT user_id FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        if not row or (row["user_id"] != who["id"] and who["role"] != "admin"):
            raise HTTPException(404, "Session not found")
        c.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))
    security.audit(who["username"], "session_revoke", session_id)
    return {"ok": True}
