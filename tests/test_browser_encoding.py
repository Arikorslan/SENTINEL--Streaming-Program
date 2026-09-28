"""Emulate legacy Windows file decoding without requiring a Windows runner."""
from pathlib import Path
from test_api import client

def test_browser_routes_use_explicit_utf8(client,monkeypatch):
    original=Path.read_text
    def legacy_default(self,*args,**kwargs):
        if self.name=='index.html':
            assert kwargs.get('encoding')=='utf-8'
            return self.read_bytes().decode(kwargs.get('encoding') or 'cp1252')
        return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',legacy_default)
    for path,content_type in [('/','text/html'),('/assets/app.js','text/javascript'),('/assets/app.css','text/css')]:
        response=client.get(path)
        assert response.status_code==200
        assert content_type in response.headers['content-type']
        assert len(response.content)>100
