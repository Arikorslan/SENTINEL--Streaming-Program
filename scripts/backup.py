"""Offline backup. Stop the server before invoking; backup includes sensitive key/media."""

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("data", type=Path)
p.add_argument("output", type=Path, help="Destination .zip outside data directory")
p.add_argument(
    "--server-stopped",
    action="store_true",
    help="Confirm the server is stopped; cannot be detected automatically",
)
a = p.parse_args()
if not a.server_stopped:
    p.error("Stop Sentinel first, then pass --server-stopped")
source = a.data.resolve()
target = a.output.resolve()
if (
    not source.is_dir()
    or not (source / "sentinel.sqlite3").is_file()
    or not (source / "credentials.key").is_file()
):
    p.error("Not a complete Sentinel data directory")
if target.is_relative_to(source) or target.suffix != ".zip":
    p.error("Choose a .zip outside the data directory")
if target.exists():
    p.error("Destination already exists; refuse to overwrite")
target.parent.mkdir(parents=True, exist_ok=True)
fd, name = tempfile.mkstemp(prefix=".sentinel-backup-", suffix=".zip", dir=target.parent)
os.close(fd)
tmp = Path(name)
try:
    manifest = {}
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as z:
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise RuntimeError("Refusing symlink in data directory")
            if path.is_file():
                rel = path.relative_to(source).as_posix()
                with path.open("rb") as f:
                    manifest[rel] = hashlib.file_digest(f, "sha256").hexdigest()
                z.write(path, "data/" + rel)
        z.writestr("manifest.sha256.json", json.dumps(manifest, indent=2))
    # x mode avoids accidental overwrite by a parallel invocation.
    with target.open("xb") as output, tmp.open("rb") as input_file:
        target.chmod(0o600)
        import shutil

        shutil.copyfileobj(input_file, output)
    print(f"Backup saved to {target}. It contains the decryption key: encrypt and protect it.")
finally:
    tmp.unlink(missing_ok=True)
