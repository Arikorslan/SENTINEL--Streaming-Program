import ipaddress
import re
import socket
from typing import Literal
from urllib.parse import urlsplit, unquote
from pydantic import BaseModel, Field, model_validator, ConfigDict
from .config import NETWORKS, CAMERA_HOSTS
from .target_policy import normalize_target, require_allowed_target

class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)

class CameraInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    kind: Literal['ip','usb'] = 'ip'
    rtsp_url: str = Field(default='', max_length=2048, exclude=True, repr=False)
    host: str = ''
    port: int = Field(default=554, ge=1, le=65535)
    path: str = '/Streaming/Channels/102'
    username: str = Field(default='', max_length=100)
    password: str = Field(default='', max_length=256)
    usb_index: int = Field(default=0, ge=0, le=15)
    onvif_port: int = Field(default=80, ge=1, le=65535)
    recording: bool = False
    motion: bool = True
    ai: bool = False
    motion_threshold: float = Field(default=0.025, ge=0.001, le=1)
    fps: int = Field(default=8, ge=1, le=20)

    @model_validator(mode='before')
    @classmethod
    def parse_rtsp_url(cls, value):
        if not isinstance(value, dict):
            return value
        data = dict(value)
        raw = data.get('rtsp_url', '')
        # Also accept an RTSP URL pasted into the legacy IP field.
        if not raw and isinstance(data.get('host'), str) and data['host'].strip().lower().startswith('rtsp://'):
            raw = data['host']
        if not isinstance(raw, str):
            return data  # Let the typed field report a validation error.
        raw = raw.strip()
        if not raw:
            return data
        if data.get('kind', 'ip') != 'ip':
            raise ValueError('RTSP URLs are only valid for IP cameras')
        if len(raw) > 2048 or any(ord(c) < 33 or ord(c) == 127 for c in raw):
            raise ValueError('RTSP URL is too long or contains whitespace/control characters; URL-encode special characters')
        try:
            parsed = urlsplit(raw)
            port = parsed.port
        except ValueError:
            raise ValueError('Invalid RTSP URL or port') from None
        if parsed.scheme.lower() != 'rtsp' or not parsed.hostname:
            raise ValueError('Use rtsp://camera-host:port/path')
        if parsed.fragment:
            raise ValueError('RTSP URLs cannot contain a fragment; encode # in passwords as %23')
        if port is not None and not 1 <= port <= 65535:
            raise ValueError('RTSP port must be between 1 and 65535')
        # Decode userinfo once; source() re-encodes it when opening the stream.
        if parsed.username is not None:
            if not parsed.username:
                raise ValueError('Embedded RTSP credentials require a nonempty username')
            if re.search(r'%(?![0-9a-fA-F]{2})', (parsed.username or '')+(parsed.password or '')):
                raise ValueError('Invalid percent encoding in RTSP credentials')
            try:
                data['username'] = unquote(parsed.username, errors='strict')
                data['password'] = unquote(parsed.password or '', errors='strict')
            except UnicodeDecodeError:
                raise ValueError('RTSP credentials must use valid UTF-8 percent encoding') from None
            if any(ord(c) < 32 or ord(c) == 127 for c in data['username']+data['password']):
                raise ValueError('Control characters are not permitted in RTSP credentials')
        data['host'] = parsed.hostname
        data['port'] = port if port is not None else 554
        data['path'] = (parsed.path or '/') + ('?'+parsed.query if parsed.query else '')
        # Keep only canonical fields. Never serialize or retain a second raw credential URL.
        data['rtsp_url'] = ''
        return data

    @model_validator(mode='after')
    def validate_syntax(self):
        if self.kind == 'ip':
            self.host = normalize_target(self.host)
            if not re.fullmatch(r"/[A-Za-z0-9_./?=&%+~!$'()*,:;@-]{0,500}", self.path) or '..' in self.path:
                raise ValueError('Invalid RTSP path')
        return self


def authorize_camera(camera):
    if camera.kind == 'ip':
        camera.host = require_allowed_target(camera.host,camera.port,NETWORKS,CAMERA_HOSTS)
    return camera


class Camera(CameraInput):
    @model_validator(mode='after')
    def validate_target(self):
        return authorize_camera(self)


class TargetApproval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    target: str = Field(min_length=1,max_length=253)
    port: int = Field(default=554,ge=1,le=65535)
    confirmed: Literal[True]


class PTZ(BaseModel):
    x: float = Field(default=0, ge=-1, le=1)
    y: float = Field(default=0, ge=-1, le=1)
    zoom: float = Field(default=0, ge=-1, le=1)
    duration: float = Field(default=.35, ge=.1, le=1)

class MaintenanceConfirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation: str = Field(max_length=32)
