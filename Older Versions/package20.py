from pathlib import Path
import zipfile,hashlib,json,shutil,subprocess,sys
root=Path('/home/user/sentinel');out=Path('/home/user')
excluded={'.git','.venv','.pytest_cache','__pycache__','build','dist','node_modules','.cache','sentinel-data','.mypy_cache','.ruff_cache'}
def eligible(p):
 rel=p.relative_to(root)
 if any(part in excluded or part.endswith('.egg-info') for part in rel.parts):return False
 if p.name in {'.env','.sentinel-install.json','.sentinel-install.tmp','credentials.key'}:return False
 if p.suffix in {'.pyc','.token','.sqlite3','.db','.log'}:return False
 if rel.as_posix() in {'agent/config.json','agent/config.ini'}:return False
 return p.is_file() and not p.is_symlink()
files=sorted(p for p in root.rglob('*') if eligible(p))
full=out/'Sentinel-CCTV-v0.2.0.zip';standalone=out/'Sentinel-Webcam-Agent-v0.2.0.zip'
with zipfile.ZipFile(full,'w',zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,'sentinel/'+p.relative_to(root).as_posix())
with zipfile.ZipFile(standalone,'w',zipfile.ZIP_DEFLATED) as z:
 for p in files:
  if p.relative_to(root).parts[0]=='agent':z.write(p,'Sentinel-Webcam-Agent-v0.2.0/'+p.relative_to(root).as_posix())
 z.writestr('Sentinel-Webcam-Agent-v0.2.0/START-HERE.md', '# Sentinel Webcam Agent 0.2.0\n\nDeveloped by Ariko & Arena\n\nOpen **agent/README.md** for JSON/INI settings, token enrollment, manual launch and optional Windows Task Scheduler/Linux systemd setup.\n\nThe backend must be upgraded to Sentinel 0.2.0 first. Register a device in its Devices tab and privately save the one-time token. No backend/Qt installation is required on this client device. The setup scripts install dependencies only; launching it intentionally auto-captures its first available configured webcam. Devices without webcams send status only.\n\nInstall/run only with the device owner/users’ authorization and knowledge. Physical webcams and Windows/systemd startup require target-system acceptance testing; this is not a lossless/evidentiary NVR.\n')
for p in (full,standalone):
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  assert not any(n.endswith(('.token','.sqlite3','.pyc')) or '/__pycache__/' in n for n in z.namelist())
 # Include an independently usable adjacent checksum file.
 p.with_suffix('.sha256').write_text(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n')
# Verify launcher from an independently extracted bundle and a path with spaces.
stage=out/'Standalone Agent QA'
shutil.rmtree(stage,ignore_errors=True);stage.mkdir()
with zipfile.ZipFile(standalone) as z:z.extractall(stage)
run=stage/'Sentinel-Webcam-Agent-v0.2.0/agent/run.py'
result=subprocess.run([sys.executable,str(run),'--config','/home/user/.sentinel-qa20/agent.json','--check-config'],capture_output=True,text=True,timeout=20)
assert result.returncode==0,result.stderr
# No server/PyQt imports are part of the device-side module graph.
probe=subprocess.run([sys.executable,'-c',"import sys;sys.path.insert(0,sys.argv[1]);import agent.main;assert not any(n=='server' or n.startswith('server.') or n.startswith('PyQt6') for n in sys.modules);print('Standalone imports: no server or PyQt')",str(run.parents[1])],capture_output=True,text=True,timeout=20)
assert probe.returncode==0,probe.stderr
for p in (full,standalone):
 with zipfile.ZipFile(p) as z:print(p.name,p.stat().st_size,'bytes',len(z.namelist()),'files')
print(result.stdout.strip());print(probe.stdout.strip())
