import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from .config import DATA


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(DATA / "sentinel.sqlite3", timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def initialize() -> None:
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','operator','viewer')));
        CREATE TABLE IF NOT EXISTS sessions (
          token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS cameras (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, config TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY, camera_id TEXT, kind TEXT, details TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS recordings (
          id TEXT PRIMARY KEY, camera_id TEXT, filename TEXT UNIQUE, created REAL, size INTEGER);
        CREATE TABLE IF NOT EXISTS camera_target_approvals (
          id TEXT PRIMARY KEY, target TEXT NOT NULL, port INTEGER NOT NULL,
          approved_by TEXT NOT NULL, created REAL NOT NULL, UNIQUE(target,port));
        CREATE TABLE IF NOT EXISTS devices (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL,
          last_seen REAL NOT NULL DEFAULT 0, last_frame REAL NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'registered', camera_index INTEGER,
          camera_id TEXT UNIQUE REFERENCES cameras(id) ON DELETE SET NULL);
        CREATE TABLE IF NOT EXISTS audit (
          id INTEGER PRIMARY KEY, actor TEXT, action TEXT, target TEXT, created REAL);
        """)

        # Additive migration for databases created by 0.1.0; existing tokens remain valid.
        columns = {row["name"] for row in c.execute("PRAGMA table_info(sessions)")}
        for name, definition in {
            "session_id": "TEXT",
            "created": "REAL NOT NULL DEFAULT 0",
            "last_seen": "REAL NOT NULL DEFAULT 0",
            "user_agent": "TEXT NOT NULL DEFAULT ''",
            "client_ip": "TEXT NOT NULL DEFAULT ''",
        }.items():
            if name not in columns:
                c.execute(f"ALTER TABLE sessions ADD COLUMN {name} {definition}")
        c.execute(
            "UPDATE sessions SET session_id=lower(hex(randomblob(16))) WHERE session_id IS NULL"
        )
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS sessions_public_id ON sessions(session_id)")
