"""Parse a pasted RTSP link into separate camera fields.

The raw URL may contain a password or provider token, so it is split into host, port, path
and credentials and then discarded. Error messages never repeat the URL.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import SplitResult, unquote, urlsplit

DEFAULT_RTSP_PORT = 554
MAX_URL_LENGTH = 2048
_BAD_PERCENT = re.compile(r"%(?![0-9a-fA-F]{2})")


@dataclass(frozen=True)
class RtspParts:
    host: str
    port: int
    path: str  # includes "?query" when present
    username: str | None = None  # None when the URL has no user information
    password: str = ""


def _has_control_chars(text: str, *, allow_space: bool) -> bool:
    lowest = 32 if allow_space else 33
    return any(ord(char) < lowest or ord(char) == 127 for char in text)


def _split(raw: str) -> tuple[SplitResult, int | None]:
    if len(raw) > MAX_URL_LENGTH or _has_control_chars(raw, allow_space=False):
        raise ValueError(
            "RTSP URL is too long or contains whitespace/control characters; "
            "URL-encode special characters"
        )
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid RTSP URL or port") from None
    if parsed.scheme.lower() != "rtsp" or not parsed.hostname:
        raise ValueError("Use rtsp://camera-host:port/path")
    if parsed.fragment:
        raise ValueError("RTSP URLs cannot contain a fragment; encode # in passwords as %23")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("RTSP port must be between 1 and 65535")
    return parsed, port


def _credentials(parsed: SplitResult) -> tuple[str, str]:
    """Decode user information once; the stream opener re-encodes it."""
    if not parsed.username:
        raise ValueError("Embedded RTSP credentials require a nonempty username")
    if _BAD_PERCENT.search(parsed.username + (parsed.password or "")):
        raise ValueError("Invalid percent encoding in RTSP credentials")
    try:
        username = unquote(parsed.username, errors="strict")
        password = unquote(parsed.password or "", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("RTSP credentials must use valid UTF-8 percent encoding") from None
    if _has_control_chars(username + password, allow_space=True):
        raise ValueError("Control characters are not permitted in RTSP credentials")
    return username, password


def parse_rtsp_url(raw: str) -> RtspParts:
    """Validate and split an ``rtsp://`` URL. Raises ValueError with a safe message."""
    parsed, port = _split(raw)
    username, password = (None, "")
    if parsed.username is not None:
        username, password = _credentials(parsed)
    return RtspParts(
        host=parsed.hostname or "",  # _split() guarantees a hostname
        port=port if port is not None else DEFAULT_RTSP_PORT,
        path=(parsed.path or "/") + ("?" + parsed.query if parsed.query else ""),
        username=username,
        password=password,
    )


def pasted_url(data: dict) -> object:
    """Return the URL from ``rtsp_url``, or an rtsp:// link pasted into the legacy host field."""
    raw = data.get("rtsp_url", "")
    host = data.get("host")
    if not raw and isinstance(host, str) and host.strip().lower().startswith("rtsp://"):
        return host
    return raw
