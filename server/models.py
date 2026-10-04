import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import CAMERA_HOSTS, NETWORKS
from .rtsp import parse_rtsp_url, pasted_url
from .target_policy import normalize_target, require_allowed_target


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class CameraInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["ip", "usb"] = "ip"
    rtsp_url: str = Field(default="", max_length=2048, exclude=True, repr=False)
    host: str = ""
    port: int = Field(default=554, ge=1, le=65535)
    path: str = "/Streaming/Channels/102"
    username: str = Field(default="", max_length=100)
    password: str = Field(default="", max_length=256)
    usb_index: int = Field(default=0, ge=0, le=15)
    onvif_port: int = Field(default=80, ge=1, le=65535)
    recording: bool = False
    motion: bool = True
    ai: bool = False
    motion_threshold: float = Field(default=0.025, ge=0.001, le=1)
    fps: int = Field(default=12, ge=1, le=30)

    @model_validator(mode="before")
    @classmethod
    def expand_rtsp_url(cls, value: dict[str, Any]) -> dict[str, Any]:
        """Replace a pasted RTSP URL with canonical host/port/path/credential fields."""
        if not isinstance(value, dict):
            return value
        data = dict(value)
        raw = pasted_url(data)
        if not isinstance(raw, str):
            return data  # Let the typed field report a validation error.
        raw = raw.strip()
        if not raw:
            return data
        if data.get("kind", "ip") != "ip":
            raise ValueError("RTSP URLs are only valid for IP cameras")
        parts = parse_rtsp_url(raw)
        if parts.username is not None:
            data["username"], data["password"] = parts.username, parts.password
        data.update(host=parts.host, port=parts.port, path=parts.path)
        # Never serialize or retain a second raw credential URL.
        data["rtsp_url"] = ""
        return data

    @model_validator(mode="after")
    def validate_syntax(self) -> "CameraInput":
        if self.kind == "ip":
            self.host = normalize_target(self.host)
            if (
                not re.fullmatch(r"/[A-Za-z0-9_./?=&%+~!$'()*,:;@-]{0,500}", self.path)
                or ".." in self.path
            ):
                raise ValueError("Invalid RTSP path")
        return self


def authorize_camera(camera: "CameraInput") -> "CameraInput":
    """Resolve and enforce the destination policy for IP cameras (may raise ApprovalRequired)."""
    if camera.kind == "ip":
        camera.host = require_allowed_target(camera.host, camera.port, NETWORKS, CAMERA_HOSTS)
    return camera


class Camera(CameraInput):
    @model_validator(mode="after")
    def validate_target(self) -> "Camera":
        authorize_camera(self)
        return self


class TargetApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(min_length=1, max_length=253)
    port: int = Field(default=554, ge=1, le=65535)
    confirmed: Literal[True]


class PTZ(BaseModel):
    x: float = Field(default=0, ge=-1, le=1)
    y: float = Field(default=0, ge=-1, le=1)
    zoom: float = Field(default=0, ge=-1, le=1)
    duration: float = Field(default=0.35, ge=0.1, le=1)


class MaintenanceConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: str = Field(max_length=32)
