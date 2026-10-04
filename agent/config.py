"""Agent configuration: JSON and INI files share one schema and the same validation.

Relative paths (token, CA certificate, log) are resolved from the configuration file's folder.
"""

import configparser
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AgentConfig:
    scheme: str
    host: str
    port: int
    token_file: Path
    ca_file: Path | None
    timeout_seconds: int
    enabled: bool
    indices: tuple
    width: int
    height: int
    fps: int
    jpeg_quality: int
    backend: str
    capture_timeout_seconds: int
    heartbeat_seconds: int
    reconnect_seconds: int
    scan_interval_seconds: int
    log_file: Path

    @property
    def base_url(self) -> str:
        host = "[" + self.host + "]" if ":" in self.host else self.host
        return f"{self.scheme}://{host}:{self.port}"

    @property
    def capture_options(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("width", "height", "fps", "jpeg_quality", "backend")}


def integer(value: bool | str | int, name: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]+", str(value).strip()):
        raise ValueError(name + " must be an integer")
    value = int(value)
    if not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    return value


def boolean(value: bool | str) -> bool:
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ValueError("enabled must be true or false")


ALLOWED_KEYS = {
    "connection": {"scheme", "host", "port", "token_file", "ca_file", "timeout_seconds"},
    "capture": {
        "enabled",
        "device_index",
        "scan_indices",
        "width",
        "height",
        "fps",
        "jpeg_quality",
        "backend",
        "capture_timeout_seconds",
    },
    "runtime": {"heartbeat_seconds", "reconnect_seconds", "scan_interval_seconds", "log_file"},
}
CAPTURE_BACKENDS = ("auto", "dshow", "msmf", "v4l2")
DEFAULT_SCAN_INDICES = [0, 1, 2, 3]
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def read_sections(path: Path) -> dict[str, dict[str, Any]]:
    """Read a .json or .ini file into ``{section: {key: value}}`` and reject unknown keys."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    elif suffix == ".ini":
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(path.read_text(encoding="utf-8-sig"))
        if parser.defaults():
            raise ValueError("INI DEFAULT values are not supported; use explicit sections")
        data = {name: dict(parser[name]) for name in parser.sections()}
    else:
        raise ValueError("Configuration must be .json or .ini")
    if not isinstance(data, dict) or set(data) - set(ALLOWED_KEYS):
        raise ValueError("Unknown configuration section")
    for name, keys in ALLOWED_KEYS.items():
        section = data.setdefault(name, {})
        if not isinstance(section, dict) or set(section) - keys:
            raise ValueError("Unknown setting in " + name)
    return data


def backend_host(scheme: str, host: str) -> str:
    """Normalize the backend IP/hostname. Plain HTTP is only allowed to this computer."""
    if scheme not in ("https", "http") or not isinstance(host, str):
        raise ValueError("Invalid connection scheme/host")
    host = host.strip().lower()
    try:
        ip = ipaddress.ip_address(host)
        host, loopback = str(ip), ip.is_loopback
    except ValueError:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Invalid backend hostname") from None
        labels_ok = all(_HOST_LABEL.fullmatch(label) for label in host.split("."))
        if len(host) > 253 or not labels_ok:
            raise ValueError("host must be an IP or hostname, not a URL") from None
        loopback = host == "localhost"
    if scheme == "http" and not loopback:
        raise ValueError("Remote connections require HTTPS; HTTP is only allowed on loopback")
    return host


def resolve_path(config_dir: Path, name: str, value: str, required: bool = False) -> Path | None:
    """Resolve a path setting; relative paths are relative to the configuration file."""
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValueError(name + " is required")
    if not value.strip():
        return None
    candidate = Path(value).expanduser()
    return (candidate if candidate.is_absolute() else config_dir / candidate).resolve()


def required_path(config_dir: Path, name: str, value: str) -> Path:
    """Like :func:`resolve_path`, but the setting must be present."""
    resolved = resolve_path(config_dir, name, value, required=True)
    if resolved is None:  # resolve_path already rejects blanks; keeps the type exact
        raise ValueError(name + " is required")
    return resolved


def camera_indices(
    capture: dict[str, Any],
) -> tuple[int, ...]:
    """Return the webcam indices to try: one fixed index, or a de-duplicated scan list."""
    device = capture.get("device_index", "auto")
    if device != "auto":
        return (integer(device, "device_index", 0, 15),)
    raw = capture.get("scan_indices", DEFAULT_SCAN_INDICES)
    if isinstance(raw, str):
        raw = [value.strip() for value in raw.split(",")]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 16:
        raise ValueError("scan_indices must contain 1–16 indices")
    return tuple(dict.fromkeys(integer(value, "camera index", 0, 15) for value in raw))


def load_config(filename: str | Path) -> AgentConfig:
    """Load and fully validate a JSON or INI agent configuration."""
    path = Path(filename).expanduser().resolve()
    data = read_sections(path)
    connection, capture, runtime = data["connection"], data["capture"], data["runtime"]
    scheme = connection.get("scheme", "https")
    host = backend_host(scheme, connection.get("host", ""))
    token = required_path(path.parent, "token_file", connection.get("token_file", ""))
    ca = resolve_path(path.parent, "ca_file", connection.get("ca_file", ""))
    if ca and not ca.is_file():
        raise ValueError("ca_file does not exist")
    indices = camera_indices(capture)
    backend = capture.get("backend", "auto")
    if backend not in CAPTURE_BACKENDS:
        raise ValueError("backend must be auto, dshow, msmf, or v4l2")

    def number(section: dict[str, Any], key: str, default: int, low: int, high: int) -> int:
        return integer(section.get(key, default), key, low, high)

    result = AgentConfig(
        scheme=scheme,
        host=host,
        port=number(connection, "port", 8443, 1, 65535),
        token_file=token,
        ca_file=ca,
        timeout_seconds=number(connection, "timeout_seconds", 10, 2, 60),
        enabled=boolean(capture.get("enabled", True)),
        indices=indices,
        width=number(capture, "width", 960, 160, 1280),
        height=number(capture, "height", 540, 90, 720),
        fps=number(capture, "fps", 10, 1, 15),
        jpeg_quality=number(capture, "jpeg_quality", 75, 30, 90),
        backend=backend,
        capture_timeout_seconds=number(capture, "capture_timeout_seconds", 8, 3, 60),
        heartbeat_seconds=number(runtime, "heartbeat_seconds", 10, 2, 30),
        reconnect_seconds=number(runtime, "reconnect_seconds", 5, 1, 60),
        scan_interval_seconds=number(runtime, "scan_interval_seconds", 30, 5, 600),
        log_file=required_path(path.parent, "log_file", runtime.get("log_file", "agent.log")),
    )
    if result.log_file in (path, token, ca):
        raise ValueError(
            "Log file must not overwrite configuration, credential or certificate files"
        )
    return result


def read_token(path: Path) -> str:
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise ValueError("Token file must be owner-only; use chmod 600 on Linux")
    token = path.read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Token file must contain only the issued device token")
    return token
