from pathlib import Path
import ast,re,shutil
root=Path('/home/user/sentinel');p=root/'server/app.py';source=p.read_text();tree=ast.parse(source);lines=source.splitlines(keepends=True)
def segment(node):
 start=min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])])-1
 return ''.join(lines[start:node.end_lineno])+'\n\n'
api=root/'server/api';api.mkdir(exist_ok=True);(api/'__init__.py').write_text('"""HTTP adapters. Business state is owned by server.runtime and component services."""\n')
(root/'server/runtime.py').write_text('''"""Single-process runtime objects shared by HTTP adapters and lifecycle hooks."""
import threading
import secrets
from collections import OrderedDict
from .engine import Engine
from . import security
engine=Engine()
mutation_lock=threading.Lock()
ptz_lock=threading.Lock()
login_lock=threading.Lock()
recording_test_lock=threading.Lock()
attempts=OrderedDict()
dummy_hash=security.hasher.hash(secrets.token_urlsafe(24))
''')
fn={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
headers={
'auth':'''import time
from collections import deque
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from .. import config, security
from ..models import Login
from ..store import db
from ..runtime import attempts, login_lock, dummy_hash
from .dependencies import user, admin, token_from
router=APIRouter()
''',
'cameras':'''import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, Response
from .. import config, security, settings
from ..models import CameraInput, PTZ, authorize_camera
from ..target_policy import ApprovalRequired
from ..store import db
from ..runtime import engine, mutation_lock, ptz_lock
from .dependencies import user, admin, operator, get_camera
router=APIRouter()
''',
'library':'''from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from .. import config
from ..store import db
from ..logging_setup import recent_logs
from .dependencies import user, admin
router=APIRouter()
''',
'network':'''import uuid
import time
from fastapi import APIRouter, Depends, HTTPException
from .. import config, security
from ..models import CameraInput, TargetApproval
from ..target_policy import inspect_target, resolve_target
from ..store import db
from .dependencies import admin
router=APIRouter()
''',
'preferences':'''from fastapi import APIRouter, Depends, HTTPException
from .. import security, settings
from ..runtime import mutation_lock
from .dependencies import admin
router=APIRouter()
''',
'maintenance':'''from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from .. import config, security
from ..models import MaintenanceConfirmation
from ..store import db
from ..runtime import engine, mutation_lock, recording_test_lock
from .dependencies import admin, get_camera
router=APIRouter()
'''}
groups={'auth':['login','logout','me','sessions','revoke_other_sessions','revoke_session'],
'cameras':['cameras','create_camera','features','delete_camera','snapshot','ptz'],
'library':['events','recordings','video','audit','logs'],
'network':['check_camera_target','approve_camera_target','list_camera_targets','forget_camera_target'],
'preferences':['get_settings','put_settings','camera_defaults'],
'maintenance':['recording_diagnostics','recording_self_test','finalize_recording','maintain_data']}
# Use original route function names rather than guessing.
print('Route functions:',[n for n in fn if n not in ('lifespan','validation_error','boundary','request_logging','token_from','user','operator','admin','get_camera')])
for name,names in groups.items():
 for f in names:
  if f not in fn:
   # Existing ONVIF route is named move in some releases.
   raise RuntimeError('Missing '+f)
 body=''.join(segment(fn[f]) for f in names).replace('@app.','@router.')
 # Deferred imports now have one additional package level.
 body=re.sub(r'from \.(ptz|recording_tools|logging_setup|engine) import',r'from ..\1 import',body)
 if name=='cameras':body=body.replace('from .engine import','from ..engine import')
 (api/(name+'.py')).write_text(headers[name]+'\n'+body)
(api/'dependencies.py').write_text('''"""Authentication/authorization and camera lookup dependencies."""
from fastapi import Depends, HTTPException, Request
from .. import security
from ..store import db
from ..engine import load_config

'''+''.join(segment(fn[f]) for f in ['token_from','user','operator','admin','get_camera']))
# Split the formerly embedded assets into separately maintained UTF-8 files.
web=root/'server/web';web.mkdir(exist_ok=True);html=(root/'server/index.html').read_text()
for marker,filename in [('SCRIPT','app.js'),('STYLE','app.css')]:
 content=html.split('<!--'+marker+'\n',1)[1].split('\nEND'+marker+'-->',1)[0]
 (web/filename).write_text(content+'\n')
 html=re.sub(r'<!--'+marker+r'\n.*?\nEND'+marker+r'-->','',html,flags=re.S)
(web/'index.html').write_text(html);(root/'server/index.html').unlink()
(api/'web.py').write_text('''"""Serve bundled frontend files; never accept arbitrary filesystem paths."""
from pathlib import Path
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import HTMLResponse
router=APIRouter()
WEB=Path(__file__).resolve().parents[1]/'web'

@router.get('/', response_class=HTMLResponse)
def index():
    return (WEB/'index.html').read_text(encoding='utf-8')

@router.get('/assets/{filename}')
def asset(filename: str):
    allowed={'app.js':'text/javascript','app.css':'text/css','agents.js':'text/javascript'}
    if filename not in allowed:raise HTTPException(404)
    return Response((WEB/filename).read_text(encoding='utf-8'),media_type=allowed[filename])

@router.get('/health')
def health():
    return {'status':'ok','version':'0.2.0'}
''')
(root/'server/middleware.py').write_text('''"""Body bounds, CSRF/origin checks and sanitized request logging."""
import time
import uuid
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from . import config
from .logging_setup import event

'''+''.join(segment(fn[n]).replace('@app.exception_handler(RequestValidationError)\n','').replace("@app.middleware('http')\n",'') for n in ['validation_error','boundary','request_logging']))
p.write_text('''"""ASGI composition root. Public launch path remains server.app:app."""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from . import settings,security
from .runtime import engine,attempts
from .store import initialize
from .logging_setup import configure_logging,event
from .middleware import boundary,request_logging,validation_error
from .api import auth,cameras,library,network,preferences,maintenance,web

@asynccontextmanager
async def lifespan(app):
    initialize();settings.load();configure_logging();security.cipher()
    event('server_start')
    await asyncio.to_thread(engine.start)
    try:yield
    finally:
        await asyncio.to_thread(engine.stop)
        event('server_stop')

app=FastAPI(title='Sentinel CCTV',version='0.2.0',lifespan=lifespan,
            docs_url=None,redoc_url=None,openapi_url=None)
app.add_exception_handler(RequestValidationError,validation_error)
app.middleware('http')(boundary)
app.middleware('http')(request_logging)
for module in (web,auth,cameras,library,network,preferences,maintenance):
    app.include_router(module.router)
''')
# Keep installed package discovery explicit but recursive.
p=root/'pyproject.toml';s=p.read_text().replace('version = "0.1.9"','version = "0.2.0"').replace('packages = ["server", "desktop"]\n','')
s=s.replace('server = ["*.html"]','server = ["web/*.html", "web/*.js", "web/*.css", "**/*.md"]\nagent = ["*.json", "*.ini", "*.txt", "*.md", "scripts/*", "services/*"]\n\n[tool.setuptools.packages.find]\ninclude = ["server*", "desktop*", "agent*"]')
s=s.replace('sentinel-desktop = "desktop.main:main"','sentinel-desktop = "desktop.main:main"\nsentinel-agent = "agent.main:main"');p.write_text(s)
# JS regression test reads the extracted script, not the former HTML container.
p=root/'tests/web_approval_check.cjs';s=p.read_text().replace("fs.readFileSync('server/index.html','utf8')","fs.readFileSync('server/web/app.js','utf8')");p.write_text(s)
