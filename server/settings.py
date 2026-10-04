"""Validated, persistent administrator preferences; deployment secrets are never exposed."""

import ipaddress
import os
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import __version__, config
from .store import db

lock = threading.RLock()


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    max_cameras: int = Field(default=config.MAX_CAMERAS, ge=1, le=64)
    quota_gb: float = Field(default=config.QUOTA_GB, ge=1, le=100000)
    retention_days: int = Field(default=config.RETENTION_DAYS, ge=1, le=3650)
    session_hours: int = Field(default=config.SESSION_TTL // 3600, ge=1, le=168)
    default_recording: bool = False
    default_motion: bool = True
    default_ai: bool = False

    camera_networks: list[str] = Field(
        default=[str(n) for n in config.NETWORKS],
        max_length=64,
        description=(
            "Allowed camera CIDRs; one per line. Changes affect future enrollment, not existing"
            " streams. Unsafe destinations stay blocked."
        ),
    )
    configured_hosts: list[str] = Field(
        default=sorted(config.CAMERA_HOSTS),
        max_length=200,
        description=(
            "Exact trusted hostnames, one per line. Allows their RTSP ports; use per-port host"
            " approvals for narrower access."
        ),
    )
    default_fps: int = Field(
        default=12,
        ge=1,
        le=30,
        description=(
            "New-camera motion/recording FPS (not the camera's own FPS). Live view speed is set by"
            " live stream max FPS."
        ),
    )
    default_motion_threshold: float = Field(
        default=0.025,
        ge=0.001,
        le=1,
        description="New-camera fraction of changed pixels needed for motion.",
    )
    default_port: int = Field(
        default=554, ge=1, le=65535, description="New-camera RTSP port; full URLs override this."
    )
    default_onvif_port: int = Field(default=80, ge=1, le=65535)
    default_usb_index: int = Field(default=0, ge=0, le=15)
    default_path: str = Field(
        default="/Streaming/Channels/102",
        max_length=500,
        description="New-camera path only. Do not put credentials or query tokens here.",
    )
    segment_seconds: int = Field(
        default=60,
        ge=10,
        le=600,
        description="A recording appears only after a segment finishes and is encoded. No audio.",
    )
    min_free_mb: int = Field(
        default=512,
        ge=64,
        le=1048576,
        description="Recording pauses below this free-disk threshold (MiB).",
    )
    encoder_timeout: int = Field(
        default=90, ge=10, le=600, description="Maximum seconds to finalize a recording segment."
    )
    preview_width: int = Field(
        default=960,
        ge=160,
        le=1920,
        description=(
            "Maximum processed video width. Applies after camera reconnect/restart; affects"
            " recordings too."
        ),
    )
    preview_height: int = Field(
        default=540,
        ge=90,
        le=1080,
        description="Maximum processed video height; after reconnect/restart.",
    )
    jpeg_quality: int = Field(
        default=75,
        ge=30,
        le=95,
        description="Live view JPEG quality. Lower values use less bandwidth for remote viewing.",
    )
    live_stream_max_fps: int = Field(
        default=15,
        ge=1,
        le=30,
        description=(
            "Live view frames per second while someone is watching. Higher is smoother but uses"
            " more CPU and bandwidth; lower it for slow remote links or a Raspberry Pi."
        ),
    )
    max_live_streams: int = Field(
        default=32,
        ge=1,
        le=256,
        description=(
            "Maximum simultaneous live video streams; extra viewers fall back to snapshots."
        ),
    )
    hardware_decode: Literal["auto", "off", "d3d11", "vaapi", "mfx"] = Field(
        default="auto",
        description=(
            "GPU video decoding for IP cameras: auto tries the GPU and falls back to the CPU;"
            " d3d11 = Windows, vaapi = Linux Intel/AMD, mfx = Intel Quick Sync. Applies on the"
            " next camera connection."
        ),
    )
    hardware_encoder: Literal[
        "auto", "off", "nvenc", "qsv", "amf", "videotoolbox", "vaapi", "v4l2m2m"
    ] = Field(
        default="auto",
        description=(
            "GPU H.264 encoder for recordings: auto tests NVIDIA NVENC, Intel QSV, AMD AMF,"
            " VAAPI and Raspberry Pi V4L2 and uses the first that works; any failure falls back"
            " to CPU libx264."
        ),
    )
    reconnect_seconds: int = Field(default=5, ge=1, le=120)
    open_timeout_ms: int = Field(
        default=5000, ge=1000, le=60000, description="RTSP open timeout. Used on next connection."
    )
    read_timeout_ms: int = Field(
        default=5000, ge=1000, le=60000, description="RTSP read timeout. Used on next connection."
    )
    motion_cooldown_seconds: int = Field(default=15, ge=1, le=3600)
    ai_interval_seconds: int = Field(default=5, ge=1, le=300)
    ai_confidence: float = Field(default=0.5, ge=0.05, le=0.99)
    ai_image_size: int = Field(
        default=320,
        ge=160,
        le=1280,
        multiple_of=32,
        description=(
            "AI input size in pixels (multiple of 32). 320 suits CPUs; 640 detects small/distant"
            " objects better and is recommended with a GPU."
        ),
    )
    ai_device: Literal["auto", "cpu", "cuda", "mps"] = Field(
        default="auto",
        description=(
            "RESTART: AI processor. auto uses an NVIDIA GPU (CUDA) or Apple GPU (MPS) when"
            " PyTorch supports it, otherwise the CPU."
        ),
    )
    event_retention_days: int = Field(
        default=30,
        ge=1,
        le=3650,
        description="Automatic activity/alert retention; audit retention stays 90 days.",
    )
    log_max_mb: int = Field(
        default=5, ge=1, le=100, description="Application log rotation size (MiB)."
    )
    log_backups: int = Field(default=5, ge=1, le=20)
    ffmpeg_path: str = Field(
        default=os.getenv("SENTINEL_FFMPEG_PATH", ""),
        max_length=1024,
        description=(
            "RESTART: trusted local FFmpeg executable, e.g. C:\\ffmpeg\\bin\\ffmpeg.exe. Blank"
            " searches backend PATH."
        ),
    )
    ai_model: str = Field(
        default=config.AI_MODEL,
        max_length=1024,
        description=(
            "RESTART: trusted local AI model file. Loading a model can execute code; do not use"
            " untrusted downloads."
        ),
    )
    secure_cookies: bool = Field(
        default=config.COOKIE_SECURE,
        description="RESTART: enabled for HTTPS. Disabling is for loopback development only.",
    )
    allowed_origins: list[str] = Field(
        default=sorted(config.ORIGINS),
        min_length=1,
        max_length=32,
        description=(
            "RESTART: exact HTTP(S) browser origins, one per line. Include your dashboard origin to"
            " avoid lockout."
        ),
    )
    rtsp_transport: Literal["tcp", "udp"] = Field(
        default="tcp",
        description="RESTART: TCP (recommended) or UDP for native RTSP capture.",
    )
    low_latency_capture: bool = Field(
        default=True,
        description=(
            "RESTART: minimize RTSP buffering for lower live delay. Disable if a camera shows"
            " grey or smeared frames."
        ),
    )
    listen_host: str = Field(
        default=os.getenv("SENTINEL_HOST", "127.0.0.1"),
        description=(
            "RESTART via supplied launcher: bind IP; 0.0.0.0 exposes all IPv4 interfaces. Use"
            " firewall/VPN/HTTPS."
        ),
    )
    listen_port: int = Field(
        default=int(os.getenv("SENTINEL_PORT", "8000")),
        ge=1024,
        le=65535,
        description=(
            "RESTART via supplied launcher: backend port. Also update browser origin and desktop"
            " backend URL."
        ),
    )

    @field_validator("camera_networks")
    @classmethod
    def networks(cls, values: list[str]) -> list[str]:
        result = []
        for value in values:
            try:
                net = ipaddress.ip_network(value.strip(), strict=True)
            except ValueError:
                raise ValueError("Enter canonical camera CIDRs, such as 192.168.1.0/24") from None
            if net.prefixlen < (8 if net.version == 4 else 16):
                raise ValueError("Network is too broad; use narrower camera subnets")
            if str(net) not in result:
                result.append(str(net))
        return result

    @field_validator("configured_hosts")
    @classmethod
    def hosts(cls, values: list[Any]) -> list[Any]:
        from .target_policy import normalize_target

        result = sorted({normalize_target(v) for v in values})
        for value in result:
            try:
                ipaddress.ip_address(value)
            except ValueError:
                continue
            raise ValueError(
                "Configured hosts accepts DNS names only; use a camera CIDR or an exact IP/port"
                " approval for IP addresses"
            )
        return result

    @field_validator("allowed_origins")
    @classmethod
    def origins(cls, values: list[str]) -> list[str]:
        result = []
        for value in values:
            try:
                u = urlsplit(value.strip())
                _port = u.port  # reading .port raises ValueError for an invalid port
                if (
                    u.scheme not in ("https", "http")
                    or not u.hostname
                    or u.username
                    or u.password
                    or u.path
                    or u.query
                    or u.fragment
                ):
                    raise ValueError()
            except ValueError:
                raise ValueError(
                    "Origins must be exact HTTP(S) origins with no path, wildcard or credentials"
                ) from None
            result.append(value.strip())
        return sorted(set(result))

    @field_validator("listen_host")
    @classmethod
    def bind_address(cls, value: str) -> str:
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            raise ValueError("Bind host must be a numeric IP address") from None

    @field_validator("default_path")
    @classmethod
    def camera_path(cls, value: str) -> str:
        import re

        if not re.fullmatch(r"/[A-Za-z0-9_./%+~!$'()*,:;@-]{0,499}", value) or ".." in value:
            raise ValueError(
                "Enter a path without credentials, query tokens, or parent directory traversal"
            )
        return value

    @field_validator("ffmpeg_path", "ai_model")
    @classmethod
    def local_path(cls, value: str) -> str:
        value = value.strip()
        if value and (not Path(value).is_absolute()):
            raise ValueError("Enter an absolute file path on the backend computer, or leave blank")
        return value


RESTART_FIELDS = (
    "ffmpeg_path",
    "ai_model",
    "ai_device",
    "low_latency_capture",
    "secure_cookies",
    "allowed_origins",
    "rtsp_transport",
    "listen_host",
    "listen_port",
)
PERFORMANCE_FIELDS = (
    "live_stream_max_fps",
    "max_live_streams",
    "hardware_decode",
    "hardware_encoder",
    "ai_device",
    "ai_image_size",
    "low_latency_capture",
    "preview_width",
    "preview_height",
    "jpeg_quality",
)
current = Settings()
active_restart = {key: getattr(current, key) for key in RESTART_FIELDS}


def runtime(name: str) -> Any:
    return getattr(current, name)


def apply(value: Settings, startup: bool = False) -> None:
    global current
    from . import engine, security

    config.MAX_CAMERAS = value.max_cameras
    config.QUOTA_GB = engine.QUOTA_GB = value.quota_gb
    config.RETENTION_DAYS = engine.RETENTION_DAYS = value.retention_days
    config.SESSION_TTL = security.SESSION_TTL = value.session_hours * 3600
    config.NETWORKS[:] = [ipaddress.ip_network(n) for n in value.camera_networks]
    config.CAMERA_HOSTS.clear()
    config.CAMERA_HOSTS.update(value.configured_hosts)
    if startup:
        config.COOKIE_SECURE = value.secure_cookies
        config.ORIGINS = set(value.allowed_origins)
        config.AI_MODEL = engine.AI_MODEL = value.ai_model
        from .acceleration import capture_options

        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = capture_options(
            value.rtsp_transport, value.low_latency_capture
        )
        active_restart.update({key: getattr(value, key) for key in RESTART_FIELDS})
    current = value.model_copy(deep=True)
    from .logging_setup import logger

    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler):
            handler.maxBytes = value.log_max_mb * 1024 * 1024
            handler.backupCount = value.log_backups


def load() -> None:
    with lock, db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT"
            " NOT NULL)"
        )
        row = c.execute("SELECT value FROM settings WHERE id=1").fetchone()
        if row:
            apply(Settings.model_validate_json(row["value"]), startup=True)
        else:
            apply(current, startup=True)


def save(value: Settings) -> None:
    with lock:
        for key in ("ffmpeg_path", "ai_model"):
            path = getattr(value, key)
            if path and path != getattr(current, key) and not Path(path).is_file():
                raise ValueError("The selected executable/model must exist on the backend computer")
        with db() as c:
            count = c.execute("SELECT count(*) FROM cameras").fetchone()[0]
            if value.max_cameras < count:
                raise ValueError("Camera limit cannot be below the number of enrolled cameras")
            c.execute(
                "INSERT INTO settings(id,value) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET"
                " value=excluded.value",
                (value.model_dump_json(),),
            )
        apply(value)


def form_schema() -> dict[str, dict[str, Any]]:
    properties = Settings.model_json_schema()["properties"]
    for key, spec in properties.items():
        if key in PERFORMANCE_FIELDS:
            group = "Performance and GPU acceleration"
        elif key in RESTART_FIELDS:
            group = "Deployment — restart required"
        elif key in ("camera_networks", "configured_hosts"):
            group = "Camera networks and trusted hosts"
        elif key.startswith("default_"):
            group = "New-camera defaults"
        elif key.startswith(("log_", "event_")):
            group = "Logs and activity retention"
        elif key.startswith(("motion_", "ai_")):
            group = "Motion and AI detection"
        elif key in (
            "segment_seconds",
            "min_free_mb",
            "encoder_timeout",
            "quota_gb",
            "retention_days",
        ):
            group = "Recording and storage"
        else:
            group = "Capture and system"
        spec["section"] = group
    return properties


def snapshot() -> dict[str, Any]:
    with lock:
        return {
            "values": current.model_dump(),
            "deployment": {
                "data_directory": str(config.DATA),
                "media_directory": str(config.MEDIA),
                "camera_networks": [str(n) for n in config.NETWORKS],
                "configured_hosts": sorted(config.CAMERA_HOSTS),
                "secure_cookies": config.COOKIE_SECURE,
                "allowed_origins": sorted(config.ORIGINS),
                "ai_model": config.AI_MODEL or "Not configured",
                "version": __version__,
            },
            "schema": form_schema(),
            "restart_fields": list(RESTART_FIELDS),
            "restart_pending": [
                key for key in RESTART_FIELDS if getattr(current, key) != active_restart[key]
            ],
            "active_restart": dict(active_restart),
            "notes": (
                "Live settings apply immediately; fields marked RESTART take effect after backend"
                " restart. Network changes affect future enrollment. Models and executable paths"
                " must be trusted. Saved settings take precedence over environment defaults."
                " Retention/quota changes may delete old recordings on the next cleanup. Session"
                " lifetime affects new logins only. Camera defaults affect new cameras only. The"
                " data directory requires an offline migration; see the deployment guide."
            ),
        }
