"""Emulate legacy Windows file decoding without requiring a Windows runner."""

from pathlib import Path


def test_browser_routes_use_explicit_utf8(client, monkeypatch):
    original = Path.read_text

    def legacy_default(self, *args, **kwargs):
        if self.name == "index.html":
            assert kwargs.get("encoding") == "utf-8"
            return self.read_bytes().decode(kwargs.get("encoding") or "cp1252")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", legacy_default)
    for path, content_type in [
        ("/", "text/html"),
        ("/assets/js/core.js", "text/javascript"),
        ("/assets/app.css", "text/css"),
    ]:
        response = client.get(path)
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]
        assert len(response.content) > 100


def test_index_loads_every_frontend_module_in_dependency_order():
    import re
    from pathlib import Path

    web = Path(__file__).resolve().parents[2] / "server" / "web"
    loaded = re.findall(
        r'src="/assets/js/([a-z]+\.js)"', (web / "index.html").read_text(encoding="utf-8")
    )
    assert sorted(loaded) == sorted(p.name for p in (web / "js").glob("*.js"))
    assert loaded[0] == "core.js" and loaded[-1] == "main.js"


def test_index_shows_single_sourced_version(client):
    from server import __version__

    page = client.get("/").text
    assert "Self-hosted · v" + __version__ in page
    assert "{{" not in page
