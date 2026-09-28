"""Optional offscreen Qt HTTP smoke test, against disposable QA backend."""
import os
import httpx
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
from desktop.main import Client
base=os.getenv('QA_URL','http://127.0.0.1:8765')
r=httpx.post(base+'/api/login',headers={'X-Sentinel-Client':'1'},json={
    'username':os.environ['QA_USER'],'password':os.environ['QA_PASSWORD']})
r.raise_for_status()
token=r.json()['token']
app=QApplication([])
Client.login=lambda self:None
window=Client()
window.base=base;window.token=token;window.role='admin'
assert window.tabs.count()==4
result=[]
def done(data):
    result.append(data)
    app.quit()
window.request('/me',done=done)
QTimer.singleShot(10000,app.quit)
app.exec()
window.timer.stop();window.metadata_timer.stop();window.temp.cleanup()
assert result and result[0]['role']=='admin'
httpx.post(base+'/api/logout',headers={'X-Sentinel-Client':'1','Authorization':'Bearer '+token})
print('PASS: Qt window, four tabs, asynchronous authenticated HTTP response')
