import json,sys,time
from pathlib import Path
sys.path.insert(0,'/home/user/sentinel')
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
from desktop.main import Client
app=QApplication([])
class QAClient(Client):
 def login(self):pass
window=QAClient();window.base='http://127.0.0.1:8767';window.show()
identity=json.loads(Path('/home/user/.sentinel-qa20/qt-identity.json').read_text());window.signed_in(identity)
window.tabs.setCurrentIndex(window.devices_index);window.devices_panel.load()
deadline=time.monotonic()+8
while not window.devices_panel.rows and time.monotonic()<deadline:app.processEvents();time.sleep(.02)
assert window.devices_panel.table.rowCount()==1
assert window.tabs.isTabVisible(window.devices_index)
window.grab().save('/home/user/sentinel/docs/reports/0.2.0/devices-desktop.png')
# Verify session clear also clears and dismisses an open one-time credential dialog.
QTimer.singleShot(40,window.clear_live_session)
window.devices_panel.show_token({'token':'test-only-placeholder-not-a-real-credential'})
assert window.devices_panel.token_dialog is None
assert window.devices_panel.table.rowCount()==0 and not window.tabs.isTabVisible(window.devices_index)
window.close();app.processEvents()
Path('/home/user/sentinel/docs/reports/0.2.0/desktop.txt').write_text('Real PyQt6 offscreen Linux window + asynchronous request to running backend: admin Devices visibility and populated status table, screenshot, session-clear dismisses/clears credential dialog and hides/resets Devices. Existing grid present. Not a Windows playback/hardware test.\n')
print('Native Devices async load and credential/session clearing passed.')
