"""HTTP helpers for the desktop client.

Requests run asynchronously on Qt's event loop, so the window never freezes.
These helpers hold no widget state, which keeps them easy to test.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

from PyQt6.QtCore import QUrl
from PyQt6.QtNetwork import QNetworkRequest

LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
CONNECTION_ERROR = "Connection or TLS error. Check server address and certificate."

SNAPSHOT_TIMEOUT_MS = 5_000
# Qt's transfer timeout is an inactivity timeout: a live stream is dropped (and retried) only
# when no bytes arrive for this long.
STREAM_IDLE_TIMEOUT_MS = 10_000
DEFAULT_TIMEOUT_MS = 20_000
MAINTENANCE_TIMEOUT_MS = 60_000
# Feature changes and deletes restart capture, which may wait for a blocked camera driver.
SLOW_MUTATION_TIMEOUT_MS = 750_000


def transfer_timeout_ms(path: str, method: str) -> int:
    """Return how long a request may take before Qt aborts it."""
    if path.endswith("/snapshot"):
        return SNAPSHOT_TIMEOUT_MS
    if path.endswith("/stream"):
        return STREAM_IDLE_TIMEOUT_MS
    if "/features" in path or "/finalize" in path or method == "DELETE":
        return SLOW_MUTATION_TIMEOUT_MS
    if path.startswith(("/maintenance", "/recording-")):
        return MAINTENANCE_TIMEOUT_MS
    return DEFAULT_TIMEOUT_MS


def build_request(base: str, token: str, path: str, method: str) -> QNetworkRequest:
    request = QNetworkRequest(QUrl(base + "/api" + path))
    request.setTransferTimeout(transfer_timeout_ms(path, method))
    request.setAttribute(
        QNetworkRequest.Attribute.RedirectPolicyAttribute,
        QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy,
    )
    request.setRawHeader(b"X-Sentinel-Client", b"1")
    request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
    if token:
        request.setRawHeader(b"Authorization", ("Bearer " + token).encode())
    return request


def error_message(raw: bytes) -> str:
    """Turn a backend error body into a readable message."""
    try:
        detail = json.loads(raw).get("detail", "Request failed")
    except (ValueError, AttributeError):
        return CONNECTION_ERROR
    if isinstance(detail, dict):
        detail = detail.get("message", "Request failed")
    if isinstance(detail, list):
        detail = "; ".join(
            str(item.get("msg", "Invalid value")) if isinstance(item, dict) else str(item)
            for item in detail
        )
    return str(detail)


def valid_backend_url(base: str) -> bool:
    """Accept HTTPS origins, or plain HTTP only on this computer (development).

    The URL must be an origin only: no credentials, path, query or fragment.
    """
    try:
        url = urlsplit(base)
        hostname = url.hostname
    except ValueError:
        return False
    if url.scheme not in ("http", "https") or not hostname:
        return False
    if url.username or url.password or url.path or url.query or url.fragment:
        return False
    return url.scheme == "https" or hostname in LOOPBACK_HOSTS
