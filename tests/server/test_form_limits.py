"""Both dashboards' Add-camera forms must accept exactly what the API accepts (0.3.0 regression)."""

import ast
import re
from pathlib import Path

from server.models import CameraInput

ROOT = Path(__file__).resolve().parents[2]


def _api_bounds(field: str) -> tuple[int, int, int]:
    info = CameraInput.model_fields[field]
    low = next(m.ge for m in info.metadata if hasattr(m, "ge"))
    high = next(m.le for m in info.metadata if hasattr(m, "le"))
    return info.default, low, high


def _desktop_fields() -> dict[str, tuple[int, int, int]]:
    tree = ast.parse((ROOT / "desktop" / "dialogs.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "CAMERA_PORT_FIELDS" for t in node.targets
        ):
            rows = ast.literal_eval(node.value)
            return {key: (default, low, high) for key, _label, default, low, high in rows}
    raise AssertionError("CAMERA_PORT_FIELDS not found")


def _browser_field(name: str) -> tuple[int, int, int]:
    html = (ROOT / "server" / "web" / "index.html").read_text(encoding="utf-8")
    match = re.search(r'<input\s+name="' + name + r'"(?P<attrs>[^>]*)>', html)
    assert match, name
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', match["attrs"]))
    return int(attrs["value"]), int(attrs["min"]), int(attrs["max"])


def test_desktop_camera_form_matches_api() -> None:
    fields = _desktop_fields()
    for key in ("fps", "port", "onvif_port", "usb_index"):
        assert fields[key] == _api_bounds(key), key


def test_browser_camera_form_fps_matches_api() -> None:
    assert _browser_field("fps") == _api_bounds("fps")
