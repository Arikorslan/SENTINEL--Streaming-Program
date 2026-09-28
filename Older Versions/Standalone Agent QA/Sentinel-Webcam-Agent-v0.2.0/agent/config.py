"""JSON/INI configuration with equivalent validation and config-relative paths."""

import configparser
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path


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
    def base_url(self):
        host = "[" + self.host + "]" if ":" in self.host else self.host
        return f"{self.scheme}://{host}:{self.port}"

    @property
    def capture_options(self):
        return {
            k: getattr(self, k)
            for k in ("width", "height", "fps", "jpeg_quality", "backend")
        }


def integer(value, name, lo, hi):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]+", str(value).strip()):
        raise ValueError(name + " must be an integer")
    value = int(value)
    if not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    return value


def boolean(value):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ValueError("enabled must be true or false")


def load_config(filename):
    path = Path(filename).expanduser().resolve()
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    elif path.suffix.lower() == ".ini":
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(path.read_text(encoding="utf-8-sig"))
        if parser.defaults():
            raise ValueError(
                "INI DEFAULT values are not supported; use explicit sections"
            )
        data = {name: dict(parser[name]) for name in parser.sections()}
    else:
        raise ValueError("Configuration must be .json or .ini")
    if not isinstance(data, dict) or set(data) - {"connection", "capture", "runtime"}:
        raise ValueError("Unknown configuration section")
    allowed = {
        "connection": {
            "scheme",
            "host",
            "port",
            "token_file",
            "ca_file",
            "timeout_seconds",
        },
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
        "runtime": {
            "heartbeat_seconds",
            "reconnect_seconds",
            "scan_interval_seconds",
            "log_file",
        },
    }
    for name, keys in allowed.items():
        section = data.setdefault(name, {})
        if not isinstance(section, dict) or set(section) - keys:
            raise ValueError("Unknown setting in " + name)
    connection, capture, runtime = (
        data[n] for n in ("connection", "capture", "runtime")
    )
    scheme = connection.get("scheme", "https")
    host = connection.get("host", "")
    if scheme not in ("https", "http") or not isinstance(host, str):
        raise ValueError("Invalid connection scheme/host")
    host = host.strip().lower()
    try:
        ip = ipaddress.ip_address(host)
        host = str(ip)
        loopback = ip.is_loopback
    except ValueError:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Invalid backend hostname") from None
        if len(host) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", v)
            for v in host.split(".")
        ):
            raise ValueError("host must be an IP or hostname, not a URL")
        loopback = host == "localhost"
    if scheme == "http" and not loopback:
        raise ValueError(
            "Remote connections require HTTPS; HTTP is only allowed on loopback"
        )

    def local(name, value, required=False):
        if not isinstance(value, str) or (required and not value.strip()):
            raise ValueError(name + " is required")
        if not value.strip():
            return None
        p = Path(value).expanduser()
        return (path.parent / p).resolve() if not p.is_absolute() else p.resolve()

    token = local("token_file", connection.get("token_file", ""), True)
    ca = local("ca_file", connection.get("ca_file", ""))
    if ca and not ca.is_file():
        raise ValueError("ca_file does not exist")
    device = capture.get("device_index", "auto")
    if device == "auto":
        raw = capture.get("scan_indices", [0, 1, 2, 3])
        if isinstance(raw, str):
            raw = [v.strip() for v in raw.split(",")]
        if not isinstance(raw, list) or not 1 <= len(raw) <= 16:
            raise ValueError("scan_indices must contain 1–16 indices")
        indices = tuple(dict.fromkeys(integer(v, "camera index", 0, 15) for v in raw))
    else:
        indices = (integer(device, "device_index", 0, 15),)
    backend = capture.get("backend", "auto")
    if backend not in ("auto", "dshow", "msmf", "v4l2"):
        raise ValueError("backend must be auto, dshow, msmf, or v4l2")
    result = AgentConfig(
        scheme,
        host,
        integer(connection.get("port", 8443), "port", 1, 65535),
        token,
        ca,
        integer(connection.get("timeout_seconds", 10), "timeout_seconds", 2, 60),
        boolean(capture.get("enabled", True)),
        indices,
        integer(capture.get("width", 960), "width", 160, 1280),
        integer(capture.get("height", 540), "height", 90, 720),
        integer(capture.get("fps", 5), "fps", 1, 10),
        integer(capture.get("jpeg_quality", 75), "jpeg_quality", 30, 90),
        backend,
        integer(
            capture.get("capture_timeout_seconds", 8), "capture_timeout_seconds", 3, 60
        ),
        integer(runtime.get("heartbeat_seconds", 10), "heartbeat_seconds", 2, 30),
        integer(runtime.get("reconnect_seconds", 5), "reconnect_seconds", 1, 60),
        integer(
            runtime.get("scan_interval_seconds", 30), "scan_interval_seconds", 5, 600
        ),
        local("log_file", runtime.get("log_file", "agent.log"), True),
    )
    if result.log_file in (path, token, ca):
        raise ValueError(
            "Log file must not overwrite configuration, credential or certificate files"
        )
    return result


def read_token(path):
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise ValueError("Token file must be owner-only; use chmod 600 on Linux")
    token = path.read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Token file must contain only the issued device token")
    return token
