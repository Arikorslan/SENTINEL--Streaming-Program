"""Build the release ZIPs (full project and standalone webcam agent) with SHA-256 files.

Usage: python scripts/package_release.py [OUTPUT_DIR]   (default: the folder above the project)
Generated, cache, dependency and local data folders are never packaged.
"""

from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "build",
    "dist",
    "sentinel-data",
    "htmlcov",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".db", ".sqlite", ".key"}
EXCLUDED_NAMES = {".coverage", "coverage.xml", "agent.json", "agent.ini", "agent.token"}
FIXED_TIME = (2026, 10, 4, 0, 0, 0)  # reproducible archives

AGENT_START_HERE = """# Sentinel Webcam Agent {version}

Developed by Ariko & Arena

Open **agent/README.md** for JSON/INI settings, token enrollment, manual launch and optional
Windows Task Scheduler / Linux systemd setup.

Works with a Sentinel backend **0.2.0 or newer** using the same protocol; existing device tokens
keep working. With a 0.3.0 backend the agent may send up to 15 frames per second (older backends
accept up to 10). Register a device in the backend's Devices tab and privately save the one-time
token. No backend or Qt installation is needed on this device. The setup scripts install
dependencies only; launching the agent captures its first available configured webcam. Devices
without a webcam send status only.

Install and run only with the device owner's and users' authorization and knowledge. Physical
webcams and Windows/systemd startup need acceptance testing on the target system.
"""


def version() -> str:
    text = (ROOT / "server" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not match:
        raise SystemExit("server/__init__.py has no __version__")
    return match.group(1)


def included(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDED_DIRS or part.endswith(".egg-info") for part in rel.parts):
        return False
    return path.suffix not in EXCLUDED_SUFFIXES and path.name not in EXCLUDED_NAMES


def add(archive: zipfile.ZipFile, name: str, data: bytes, executable: bool = False) -> None:
    info = zipfile.ZipInfo(name, FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (0o755 if executable else 0o644) << 16
    archive.writestr(info, data)


def build(target: Path, prefix: str, files: list[Path], extra: dict[str, str]) -> None:
    with zipfile.ZipFile(target, "w") as archive:
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            add(archive, f"{prefix}/{rel}", path.read_bytes(), path.suffix == ".sh")
        for name, text in extra.items():
            add(archive, f"{prefix}/{name}", text.encode("utf-8"))
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_name(target.name + ".sha256").write_text(f"{digest}  {target.name}\n")
    print(f"{target.name}: {len(files) + len(extra)} files, {target.stat().st_size:,} bytes")
    print(f"  sha256 {digest}")


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent
    out.mkdir(parents=True, exist_ok=True)
    ver = version()
    manual = ROOT / "docs" / "manual" / f"Sentinel-CCTV-User-Manual-{ver}.pdf"
    if not manual.is_file():
        raise SystemExit(
            f"missing {manual.relative_to(ROOT)}; run docs/manual/tools/build_manual.py"
        )
    project = sorted(p for p in ROOT.rglob("*") if p.is_file() and included(p))
    build(out / f"Sentinel-CCTV-v{ver}.zip", "sentinel", project, {})
    agent = sorted(p for p in (ROOT / "agent").rglob("*") if p.is_file() and included(p))
    build(
        out / f"Sentinel-Webcam-Agent-v{ver}.zip",
        f"Sentinel-Webcam-Agent-v{ver}",
        agent,
        {"START-HERE.md": AGENT_START_HERE.format(version=ver)},
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
