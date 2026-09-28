"""Preview-only native Qt launcher; production client remains unchanged."""
import os,secrets,sys
from pathlib import Path
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
from desktop.main import Client
from server.store import initialize,db
from server.security import hasher,session,audit

initialize()
with db() as c:
    row=c.execute("SELECT id FROM users WHERE username='desktop-preview'").fetchone()
    if not row:
        password=secrets.token_urlsafe(20)
        c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',
                  ('desktop-preview',hasher.hash(password),'admin'))
        Path('/home/user/.qt-preview/application-password.txt').write_text(password)
        Path('/home/user/.qt-preview/application-password.txt').chmod(0o600)
        row=c.execute("SELECT id FROM users WHERE username='desktop-preview'").fetchone()
    user_id=row['id']

class PreviewClient(Client):
    def __init__(self):
        self.skip_first_login=True
        super().__init__()
    def login(self):
        if self.skip_first_login:
            self.skip_first_login=False
            return
        return super().login()

app=QApplication(sys.argv)
app.setStyle('Fusion')
app.setStyleSheet('''QWidget {background:#101820;color:#e5ecf2;font-size:13px;}
QPushButton {background:#1c3540;border:1px solid #34505a;padding:9px;border-radius:5px;}
QPushButton:hover {border-color:#61dfc1;} QLineEdit,QComboBox,QSpinBox {padding:8px;background:#182530;}
QTabBar::tab {padding:14px;} QTabBar::tab:selected {color:#61dfc1;}
QHeaderView::section {background:#1c2a38;padding:10px;}''')
window=PreviewClient()
window.base='http://127.0.0.1:8000'
window.token=session(user_id,'Native Qt preview','127.0.0.1')
window.role='admin'
window.tabs.setTabVisible(window.settings_index,True)
window.tabs.setTabVisible(window.logs_index,True)
window.setWindowTitle('Sentinel · PyQt6 live desktop preview')
window.status.setText('2 × 2 camera wall · Click a feed for full view · Esc to return. Retail source previously returned 401 Unauthorized.')
audit('desktop-preview','desktop_preview_login')
window.showMaximized()
QTimer.singleShot(0,window.load_cameras)
QTimer.singleShot(0,window.load_metadata)
sys.exit(app.exec())
