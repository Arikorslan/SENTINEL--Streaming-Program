"""Optional ONVIF adapter. Refuses device-supplied cross-host service endpoints."""

import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from .models import PTZ


def move(config: dict[str, Any], command: "PTZ") -> None:
    from onvif import ONVIFCamera
    from requests import Session
    from zeep.transports import Transport

    class RestrictedSession(Session):
        def send(self, request: Any, **kwargs: Any) -> Any:
            url = urlsplit(request.url)
            if (
                url.scheme not in ("http", "https")
                or url.hostname != config["host"]
                or (url.port or (443 if url.scheme == "https" else 80)) != config["onvif_port"]
            ):
                raise ValueError("ONVIF service endpoint outside camera allowlist")
            kwargs["timeout"] = 5
            return super().send(request, **kwargs)

    transport = Transport(session=RestrictedSession(), timeout=5, operation_timeout=5)
    camera = ONVIFCamera(
        config["host"],
        config["onvif_port"],
        config["username"],
        config["password"],
        transport=transport,
    )
    media = camera.create_media_service()
    profiles = media.GetProfiles()
    if not profiles:
        raise RuntimeError("Camera has no ONVIF profiles")
    profile = next((p for p in profiles if getattr(p, "PTZConfiguration", None)), None)
    if profile is None:
        raise RuntimeError("No PTZ-capable ONVIF profile")
    ptz = camera.create_ptz_service()
    token = profile.token
    if not (command.x or command.y or command.zoom):
        ptz.Stop({"ProfileToken": token, "PanTilt": True, "Zoom": True})
        return
    from datetime import timedelta

    try:
        ptz.ContinuousMove(
            {
                "ProfileToken": token,
                "Velocity": {
                    "PanTilt": {"x": command.x, "y": command.y},
                    "Zoom": {"x": command.zoom},
                },
                "Timeout": timedelta(seconds=command.duration),
            }
        )
        time.sleep(command.duration)
    finally:
        # Device timeout provides a second stop mechanism if connectivity is lost.
        ptz.Stop({"ProfileToken": token, "PanTilt": True, "Zoom": True})
