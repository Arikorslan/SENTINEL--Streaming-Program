"""Outbound HTTPS only (except loopback development); no redirects or TLS bypass."""

import ssl
from typing import Any

import httpx

from . import __version__
from .config import AgentConfig


class AuthorizationLost(RuntimeError):
    pass


class DeliveryError(RuntimeError):
    pass


class Transport:
    def __init__(self, config: AgentConfig, token: str) -> None:
        self.config = config
        context = ssl.create_default_context(cafile=str(config.ca_file) if config.ca_file else None)
        self.client = httpx.Client(
            base_url=config.base_url,
            verify=context,
            trust_env=False,
            follow_redirects=False,
            timeout=config.timeout_seconds,
            headers={
                "Authorization": "Bearer " + token,
                "X-Sentinel-Client": "1",
                "User-Agent": "Sentinel-Webcam-Agent/" + __version__,
            },
        )

    def _send(self, path: str, **kwargs: Any) -> httpx.Response:
        try:
            r = self.client.post(path, **kwargs)
        except httpx.HTTPError:
            raise DeliveryError(
                "Connection/TLS failure; check routing, certificate trust and configured address"
            ) from None
        if r.status_code in (401, 403):
            raise AuthorizationLost(
                "Device authorization rejected; capture will stop. Ask the administrator to"
                " check/reissue its token."
            )
        if r.status_code in (409, 429, 503):
            raise DeliveryError(
                "Backend busy or camera limit reached (HTTP "
                + str(r.status_code)
                + "); dropping frames and retrying"
            )
        if r.status_code != 200:
            raise DeliveryError(
                "Upload rejected (HTTP "
                + str(r.status_code)
                + "); verify backend version and agent settings"
            )
        return r

    def heartbeat(self, status: str, index: int | None) -> httpx.Response:
        return self._send("/api/agent/heartbeat", json={"status": status, "camera_index": index})

    def frame(self, data: bytes) -> httpx.Response:
        return self._send(
            "/api/agent/frame",
            content=data,
            headers={
                "Content-Type": "image/jpeg",
                "X-Capture-FPS": str(self.config.fps),
            },
        )

    def close(self) -> None:
        self.client.close()
