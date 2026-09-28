from pathlib import Path
import httpx
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtCore import QTimer
from desktop.main import Client
root=Path('/home/user/manual-work/screens')
class ManualClient(Client):
 def login(self):pass
app=QApplication([]);app.setStyle('Fusion')
app.setStyleSheet('''QWidget{background:#101820;color:#e5ecf2;font-size:13px;} QPushButton{background:#1c3540;border:1px solid #34505a;padding:9px;border-radius:5px;} QPushButton:hover{border-color:#61dfc1;} QLineEdit,QComboBox,QSpinBox{padding:8px;background:#182530;} QTabBar::tab{padding:14px;} QTabBar::tab:selected{color:#61dfc1;} QHeaderView::section{background:#1c2a38;padding:10px;}''')
window=ManualClient();window.base='http://127.0.0.1:8765'
r=httpx.post(window.base+'/api/login',headers={'X-Sentinel-Client':'1'},json={'username':'manual-admin','password':Path('/home/user/.manual-runtime/password').read_text()});r.raise_for_status();window.signed_in(r.json())
window.setWindowTitle('Sentinel - documentation instance (no active capture)');window.showMaximized()
def grab(name):
 app.primaryScreen().grabWindow(0).save(str(root/name))
def full():window.live_view.open_camera('manual-example')
def settings():window.tabs.setCurrentIndex(window.settings_index)
def prompt():
 window.tabs.setCurrentIndex(0)
 QTimer.singleShot(900,lambda:grab('native-host-approval.png'))
 QTimer.singleShot(1400,close_prompt)
 window.enroll_camera({'name':'Warehouse example','rtsp_url':'rtsp://camera.example.com:554/live'})
def close_prompt():
 for widget in app.topLevelWidgets():
  if isinstance(widget,QMessageBox):widget.done(QMessageBox.StandardButton.No)
QTimer.singleShot(1700,lambda:grab('native-grid.png'))
QTimer.singleShot(1900,full)
QTimer.singleShot(2300,lambda:grab('native-full-view.png'))
QTimer.singleShot(2500,settings)
QTimer.singleShot(3300,lambda:grab('native-settings.png'))
QTimer.singleShot(3380,lambda:window.tabs.setCurrentWidget(window.player_widget))
QTimer.singleShot(3520,lambda:grab('native-playback.png'))
QTimer.singleShot(3800,prompt)
QTimer.singleShot(5900,app.quit)
app.exec()
