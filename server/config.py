import ipaddress
import os
from pathlib import Path

DATA = Path(os.getenv("SENTINEL_DATA", "sentinel-data")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
MEDIA = DATA / "media"
MEDIA.mkdir(mode=0o700, exist_ok=True)
NETWORKS = [
    ipaddress.ip_network(x.strip())
    for x in os.getenv("SENTINEL_CAMERA_NETWORKS", "192.168.0.0/16,10.0.0.0/8,172.16.0.0/12").split(
        ","
    )
]
COOKIE_SECURE = os.getenv("SENTINEL_COOKIE_SECURE", "1") == "1"
ORIGINS = set(os.getenv("SENTINEL_ORIGINS", "https://localhost:8443").split(","))
MAX_CAMERAS = int(os.getenv("SENTINEL_MAX_CAMERAS", "8"))
QUOTA_GB = float(os.getenv("SENTINEL_QUOTA_GB", "20"))
RETENTION_DAYS = int(os.getenv("SENTINEL_RETENTION_DAYS", "7"))
AI_MODEL = os.getenv("SENTINEL_AI_MODEL", "")

SESSION_TTL = int(os.getenv("SENTINEL_SESSION_HOURS", "8")) * 3600
if not 3600 <= SESSION_TTL <= 7 * 86400:
    raise ValueError("SENTINEL_SESSION_HOURS must be between 1 and 168")

# Exact, operator-approved DNS names. Approved hostnames are resolved and pinned
# to an allowed address during enrollment; wildcard hostname entries are not supported.
CAMERA_HOSTS = {
    name.strip().lower().rstrip(".")
    for name in os.getenv("SENTINEL_CAMERA_HOSTS", "").split(",")
    if name.strip()
}
