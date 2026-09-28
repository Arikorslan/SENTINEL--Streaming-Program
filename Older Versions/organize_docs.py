from pathlib import Path
import os,re
root=Path('/home/user/sentinel');docs=root/'docs'
map={}
guides={'AUTOMATED_SETUP','CAMERA_GRID','DEPLOYMENT','DESTINATION_APPROVALS','RECORDING_TROUBLESHOOTING','RTSP_URLS','SESSIONS_AND_LOGGING','SETTINGS','USER_GUIDE'}
reference={'ARCHITECTURE','COMMERCIAL','SECURITY','SETTINGS_INVENTORY'}
for p in docs.iterdir():
 if not p.is_file():continue
 folder='guides' if p.stem in guides else 'reference' if p.stem in reference else 'maintenance' if p.stem=='MAINTENANCE' else 'archive/0.1.9'
 map[p]=docs/folder/p.name
original={p:p.read_text() for p in root.rglob('*.md') if '.egg-info' not in str(p)}
for old,new in map.items():new.parent.mkdir(parents=True,exist_ok=True);old.rename(new)
for old,text in original.items():
 new=map.get(old,old)
 def link(m):
  target=m[2]
  if '://' in target or target.startswith('#') or target.startswith('mailto:'):return m[0]
  base,sep,anchor=target.partition('#');dest=(old.parent/base).resolve();dest=map.get(dest,dest)
  return m[1]+os.path.relpath(dest,new.parent).replace(os.sep,'/')+(sep+anchor if sep else '')
 text=re.sub(r'(!?\[[^\]]*\]\()([^\s)]+)',link,text)
 for src,dst in map.items():text=text.replace('docs/'+src.name,str(dst.relative_to(root)))
 new.write_text(text)
