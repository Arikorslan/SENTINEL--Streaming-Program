import hashlib
import secrets
import time
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet

from .config import DATA, SESSION_TTL
from .logging_setup import event
from .store import db

hasher = PasswordHasher()


def cipher() -> Fernet:
    path = DATA / "credentials.key"
    # Exclusively created to avoid concurrent first-run key replacement.
    if not path.exists():
        try:
            with path.open("xb") as f:
                f.write(Fernet.generate_key())
            path.chmod(0o600)
        except FileExistsError:
            pass
    return Fernet(path.read_bytes())


def encrypt(value: str) -> str:
    return cipher().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return cipher().decrypt(value.encode()).decode()


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify(password: str, encoded: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def session(user_id: int, user_agent: str = "", client_ip: str = "") -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with db() as c:
        c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        c.execute(
            "INSERT INTO sessions"
            " (token, user_id, expires, session_id, created, last_seen, user_agent, client_ip)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                digest(token),
                user_id,
                now + SESSION_TTL,
                secrets.token_hex(16),
                now,
                now,
                user_agent[:300],
                client_ip[:100],
            ),
        )
        # Bound active sessions per account; expire the oldest when an eleventh is created.
        c.execute(
            "DELETE FROM sessions WHERE user_id=? AND token NOT IN "
            "(SELECT token FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT 10)",
            (user_id, user_id),
        )
    return token


def identity(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    now = time.time()
    token_hash = digest(token)
    with db() as c:
        row = c.execute(
            "SELECT users.id,username,role,sessions.last_seen FROM users JOIN sessions ON"
            " users.id=sessions.user_id WHERE token=? AND expires>?",
            (token_hash, now),
        ).fetchone()
        if row and row["last_seen"] < now - 60:
            c.execute(
                "UPDATE sessions SET last_seen=? WHERE token=? AND last_seen<?",
                (now, token_hash, now - 60),
            )
    return {key: row[key] for key in ("id", "username", "role")} if row else None


def audit(actor: str, action: str, target: str = "") -> None:
    with db() as c:
        c.execute(
            "INSERT INTO audit(actor,action,target,created) VALUES(?,?,?,?)",
            (actor, action, target, time.time()),
        )

    event("audit", actor=actor, action=action, target=target)
