from pathlib import Path
p=Path('server/settings.py');s=p.read_text();s=s.replace('import json','import json\nimport ipaddress\nimport os\nfrom pathlib import Path\nfrom urllib.parse import urlsplit').replace('BaseModel, ConfigDict, Field','BaseModel, ConfigDict, Field, field_validator')
a=s.index('current = Settings()')
s=s[:a]+'''    camera_networks: list[str] = Field(default=[str(n) for n in config.NETWORKS], max_length=64, description='Allowed camera CIDRs; one per line. Changes affect future enrollment, not existing streams. Unsafe destinations stay blocked.')
    configured_hosts: list[str] = Field(default=sorted(config.CAMERA_HOSTS), max_length=200, description='Exact trusted hostnames, one per line. Allows their RTSP ports; use per-port host approvals for narrower access.')
    default_fps: int = Field(default=8, ge=1, le=20, description='New-camera processing/recording FPS; not source FPS.')
    default_motion_threshold: float = Field(default=0.025, ge=0.001, le=1, description='New-camera fraction of changed pixels needed for motion.')
    default_port: int = Field(default=554, ge=1, le=65535, description='New-camera RTSP port; full URLs override this.')
    default_onvif_port: int = Field(default=80, ge=1, le=65535)
    default_usb_index: int = Field(default=0, ge=0, le=15)
    default_path: str = Field(default='/Streaming/Channels/102', max_length=500, description='New-camera path only. Do not put credentials or query tokens here.')
    segment_seconds: int = Field(default=60, ge=10, le=600, description='A recording appears only after a segment finishes and is encoded. No audio.')
    min_free_mb: int = Field(default=512, ge=64, le=1048576, description='Recording pauses below this free-disk threshold (MiB).')
    encoder_timeout: int = Field(default=90, ge=10, le=600, description='Maximum seconds to finalize a recording segment.')
    preview_width: int = Field(default=960, ge=160, le=1920, description='Maximum processed video width. Applies after camera reconnect/restart; affects recordings too.')
    preview_height: int = Field(default=540, ge=90, le=1080, description='Maximum processed video height; after reconnect/restart.')
    jpeg_quality: int = Field(default=75, ge=30, le=95)
    reconnect_seconds: int = Field(default=5, ge=1, le=120)
    open_timeout_ms: int = Field(default=5000, ge=1000, le=60000, description='RTSP open timeout. Used on next connection.')
    read_timeout_ms: int = Field(default=5000, ge=1000, le=60000, description='RTSP read timeout. Used on next connection.')
    motion_cooldown_seconds: int = Field(default=15, ge=1, le=3600)
    ai_interval_seconds: int = Field(default=5, ge=1, le=300)
    ai_confidence: float = Field(default=0.5, ge=0.05, le=0.99)
    event_retention_days: int = Field(default=30, ge=1, le=3650, description='Automatic activity/alert retention; audit retention stays 90 days.')
    log_max_mb: int = Field(default=5, ge=1, le=100, description='Application log rotation size (MiB).')
    log_backups: int = Field(default=5, ge=1, le=20)
    ffmpeg_path: str = Field(default=os.getenv('SENTINEL_FFMPEG_PATH',''), max_length=1024, description='RESTART: trusted local FFmpeg executable, e.g. C:\\\\ffmpeg\\\\bin\\\\ffmpeg.exe. Blank searches backend PATH.')
    ai_model: str = Field(default=config.AI_MODEL, max_length=1024, description='RESTART: trusted local AI model file. Loading a model can execute code; do not use untrusted downloads.')
    secure_cookies: bool = Field(default=config.COOKIE_SECURE, description='RESTART: enabled for HTTPS. Disabling is for loopback development only.')
    allowed_origins: list[str] = Field(default=sorted(config.ORIGINS), min_length=1, max_length=32, description='RESTART: exact HTTP(S) browser origins, one per line. Include your dashboard origin to avoid lockout.')
    rtsp_transport: str = Field(default='tcp', pattern='^(tcp|udp)$', description='RESTART: TCP (recommended) or UDP for native RTSP capture.')
    listen_host: str = Field(default=os.getenv('SENTINEL_HOST','127.0.0.1'), description='RESTART via supplied launcher: bind IP; 0.0.0.0 exposes all IPv4 interfaces. Use firewall/VPN/HTTPS.')
    listen_port: int = Field(default=int(os.getenv('SENTINEL_PORT','8000')), ge=1024, le=65535, description='RESTART via supplied launcher: backend port. Also update browser origin and desktop backend URL.')

    @field_validator('camera_networks')
    @classmethod
    def networks(cls, values):
        result=[]
        for value in values:
            try: net=ipaddress.ip_network(value.strip(),strict=True)
            except ValueError: raise ValueError('Enter canonical camera CIDRs, such as 192.168.1.0/24') from None
            if net.prefixlen < (8 if net.version==4 else 16):
                raise ValueError('Network is too broad; use narrower camera subnets')
            if str(net) not in result: result.append(str(net))
        return result

    @field_validator('configured_hosts')
    @classmethod
    def hosts(cls,values):
        from .target_policy import normalize_target
        return sorted({normalize_target(v) for v in values})

    @field_validator('allowed_origins')
    @classmethod
    def origins(cls,values):
        result=[]
        for value in values:
            try:
                u=urlsplit(value.strip());port=u.port
                if u.scheme not in ('https','http') or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:
                    raise ValueError()
            except ValueError: raise ValueError('Origins must be exact HTTP(S) origins with no path, wildcard or credentials') from None
            result.append(value.strip())
        return sorted(set(result))

    @field_validator('listen_host')
    @classmethod
    def bind_address(cls,value):
        try:return str(ipaddress.ip_address(value))
        except ValueError:raise ValueError('Bind host must be a numeric IP address') from None

    @field_validator('default_path')
    @classmethod
    def camera_path(cls,value):
        import re
        if not re.fullmatch(r"/[A-Za-z0-9_./%+~!$'()*,:;@-]{0,499}",value) or '..' in value:
            raise ValueError('Enter a path without credentials, query tokens, or parent directory traversal')
        return value

    @field_validator('ffmpeg_path','ai_model')
    @classmethod
    def local_path(cls,value):
        value=value.strip()
        if value and (not Path(value).is_absolute() or not Path(value).is_file()):
            raise ValueError('Select an existing absolute file path on the backend computer, or leave blank')
        return value

RESTART_FIELDS=('ffmpeg_path','ai_model','secure_cookies','allowed_origins','rtsp_transport','listen_host','listen_port')
current = Settings()
active_restart = {key:getattr(current,key) for key in RESTART_FIELDS}

def runtime(name):
    return getattr(current,name)

''' +s[a+len('current = Settings()\n'):]
s=s.replace('def apply(value):','def apply(value, startup=False):').replace('    current = value.model_copy()', '''    config.NETWORKS[:] = [ipaddress.ip_network(n) for n in value.camera_networks]
    config.CAMERA_HOSTS.clear();config.CAMERA_HOSTS.update(value.configured_hosts)
    if startup:
        config.COOKIE_SECURE=value.secure_cookies
        config.ORIGINS=set(value.allowed_origins)
        config.AI_MODEL=engine.AI_MODEL=value.ai_model
        os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS']='rtsp_transport;'+value.rtsp_transport
        active_restart.update({key:getattr(value,key) for key in RESTART_FIELDS})
    current = value.model_copy(deep=True)
    from .logging_setup import logger
    for handler in logger.handlers:
        if hasattr(handler,'maxBytes'):
            handler.maxBytes=value.log_max_mb*1024*1024
            handler.backupCount=value.log_backups''')
s=s.replace('apply(Settings.model_validate_json(row[\'value\']))','apply(Settings.model_validate_json(row[\'value\']),startup=True)\n        else:\n            apply(current,startup=True)')
s=s.replace("'version':'0.1.8'", "'version':'0.1.9'")
s=s.replace("'notes':'Saved settings apply immediately.","'schema':Settings.model_json_schema()['properties'],\n            'restart_fields':list(RESTART_FIELDS),\n            'restart_pending':[key for key in RESTART_FIELDS if getattr(current,key)!=active_restart[key]],\n            'active_restart':dict(active_restart),\n            'notes':'Live settings apply immediately; fields marked RESTART take effect after backend restart. Network changes affect future enrollment. Models and executable paths must be trusted. Saved settings take precedence over environment defaults.")
s=s.replace('Deployment settings are read-only and require server configuration/restart.','The data directory requires an offline migration; see the deployment guide.')
p.write_text(s)
