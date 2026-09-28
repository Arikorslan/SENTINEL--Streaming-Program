import os,secrets
from pathlib import Path
os.environ['SENTINEL_DATA']='/home/user/.manual-runtime/data'
os.environ['SENTINEL_COOKIE_SECURE']='0'
os.environ['SENTINEL_ORIGINS']='http://127.0.0.1:8765'
from server.store import initialize,db
from server.security import hasher,encrypt
from server.models import CameraInput
initialize()
password=secrets.token_urlsafe(24)
p=Path('/home/user/.manual-runtime/password');p.write_text(password);p.chmod(0o600)
with db() as c:
 c.execute('DELETE FROM sessions');c.execute('DELETE FROM users');c.execute('DELETE FROM cameras')
 c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',('manual-admin',hasher.hash(password),'admin'))
 camera=CameraInput(name='Reception - documentation example',host='192.168.50.10',recording=False,motion=True,ai=False)
 c.execute('INSERT INTO cameras VALUES(?,?,?)',('manual-example',camera.name,encrypt(camera.model_dump_json())))
from server.app import app,engine
# Documentation-only instance. The application UI is unchanged; no real capture is attempted.
engine.start=lambda:None
engine.stop=lambda:None
engine.add=lambda *args:None
engine.stop_one=lambda *args:None
import uvicorn
uvicorn.run(app,host='127.0.0.1',port=8765,workers=1,access_log=False)
