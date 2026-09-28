import json,os,subprocess,sys,time
from pathlib import Path
import httpx
root=Path('/home/user/sentinel');private=Path('/home/user/.sentinel-qa20')
password=json.loads((private/'qa.json').read_text())['password'];H={'X-Sentinel-Client':'1'}
with httpx.Client(base_url='http://127.0.0.1:8767') as c:
 identity=c.post('/api/login',headers=H,json={'username':'qa-admin','password':password}).json()
 device=c.post('/api/devices',headers=H,json={'name':'QA Linux no-camera agent'}).json()
 token=private/'device.token';token.write_text(device['token']);token.chmod(0o600)
 config=json.loads((root/'agent/config.example.json').read_text());config['connection'].update(scheme='http',host='127.0.0.1',port=8767,token_file=str(token));config['capture']['scan_indices']=[15];config['runtime']['log_file']=str(private/'client.log')
 path=private/'agent.json';path.write_text(json.dumps(config))
 assert not Path('/dev/video15').exists(),'Do not probe a real webcam during this no-camera test'
 process=subprocess.Popen([sys.executable,str(root/'agent/run.py'),'--config',str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 try:
  deadline=time.monotonic()+12
  while time.monotonic()<deadline:
   if (private/'client.log').exists() and 'Capture status: no_camera' in (private/'client.log').read_text():break
   if process.poll() is not None:raise AssertionError('Agent exited early')
   time.sleep(.2)
  else:raise AssertionError('No-camera status not reached')
 finally:process.terminate();stdout,stderr=process.communicate(timeout=15)
 assert process.returncode==0,stderr
 listed=c.get('/api/devices').json();row=next(d for d in listed if d['id']==device['id'])
 assert row['camera_id'] is None
 assert c.get('/api/cameras').json()==[]
 assert device['token'] not in stdout+stderr+(private/'client.log').read_text()
 (root/'docs/reports/0.2.0/agent-process.txt').write_text('Real Linux agent process against isolated HTTP loopback backend: credential accepted before probing; absent /dev/video15 reached no_camera, no camera enrollment/video; SIGTERM exit 0; no token in stdout/stderr/agent log. Physical webcam capture was not tested.\n')
 # Keep one no-camera row for the Qt view; no credential appears in its screenshot.
 (private/'qt-identity.json').write_text(json.dumps(identity));(private/'qt-identity.json').chmod(0o600)
print('Real isolated agent no-camera and clean-stop smoke passed.')
