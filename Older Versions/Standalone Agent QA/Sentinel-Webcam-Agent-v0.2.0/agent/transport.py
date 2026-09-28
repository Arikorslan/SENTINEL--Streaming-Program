"""Outbound HTTPS only (except loopback development); no redirects or TLS bypass."""

import ssl
import httpx


class AuthorizationLost(RuntimeError):
    pass


class DeliveryError(RuntimeError):
    pass


class Transport:
    def __init__(self, config, token):
        self.config = config
        context = ssl.create_default_context(
            cafile=str(config.ca_file) if config.ca_file else None
        )
        self.client = httpx.Client(
            base_url=config.base_url,
            verify=context,
            trust_env=False,
            follow_redirects=False,
            timeout=config.timeout_seconds,
            headers={
                "Authorization": "Bearer " + token,
                "X-Sentinel-Client": "1",
                "User-Agent": "Sentinel-Webcam-Agent/0.2.0",
            },
        )

    def _send(self, path, **kwargs):
        try:
            r = self.client.post(path, **kwargs)
        except httpx.HTTPError:
            raise DeliveryError(
                "Connection/TLS failure; check routing, certificate trust and configured address"
            ) from None
        if r.status_code in (401, 403):
            raise AuthorizationLost(
                "Device authorization rejected; capture will stop. Ask the administrator to check/reissue its token."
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

    def heartbeat(self, status, index):
        return self._send(
            "/api/agent/heartbeat", json={"status": status, "camera_index": index}
        )

    def frame(self, data):
        return self._send(
            "/api/agent/frame",
            content=data,
            headers={
                "Content-Type": "image/jpeg",
                "X-Capture-FPS": str(self.config.fps),
            },
        )

    def close(self):
        self.client.close()
