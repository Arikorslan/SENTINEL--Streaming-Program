"""Structured, bounded application logging. Never log request bodies or auth headers."""

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from typing import Any

from .config import DATA

logger = logging.getLogger("sentinel")


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        data.update(getattr(record, "fields", {}))
        return json.dumps(data, ensure_ascii=True)


def configure_logging() -> None:
    directory = DATA / "logs"
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / "application.jsonl"
    if not any(getattr(h, "baseFilename", None) == str(path) for h in logger.handlers):
        from .settings import runtime

        handler = RotatingFileHandler(
            path,
            maxBytes=int(runtime("log_max_mb")) * 1024 * 1024,
            backupCount=int(runtime("log_backups")),
            encoding="utf-8",
        )
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)
    path.chmod(0o600)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def event(name: str, **fields) -> None:
    logger.info(name, extra={"fields": fields})


def recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    path = DATA / "logs" / "application.jsonl"
    if not path.exists():
        return []
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 131072))
        if size > 131072:
            f.readline()
        lines = f.read().splitlines()
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except (ValueError, UnicodeDecodeError):
            continue
    return rows[-limit:][::-1]


def clear_application_logs() -> None:
    path = DATA / "logs" / "application.jsonl"
    handlers = [
        h
        for h in logger.handlers
        if isinstance(h, RotatingFileHandler) and h.baseFilename == str(path)
    ]
    for handler in handlers:
        handler.acquire()
    try:
        for handler in handlers:
            handler.flush()
            if handler.stream:
                handler.stream.close()
                handler.stream = None
        if path.exists():
            with path.open("w", encoding="utf-8"):
                pass
        for backup in path.parent.glob("application.jsonl.*"):
            if backup.name.rsplit(".", 1)[-1].isdigit():
                backup.unlink(missing_ok=True)
        for handler in handlers:
            handler.stream = handler._open()
    finally:
        for handler in reversed(handlers):
            handler.release()
