"""Native Qt client. Networking stays asynchronous on Qt's event loop."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QLineEdit, QDialog, QFormLayout, QComboBox,
    QCheckBox, QSpinBox, QTabWidget, QScrollArea, QTableWidget, QTableWidgetItem,
    QMessageBox, QDialogButtonBox, QInputDialog, QPlainTextEdit, QDoubleSpinBox)
from .live_view import LiveView
from .settings_panel import SettingsPanel
from .devices_panel import DevicesPanel


class Client(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Sentinel · Camera operations')
        self.resize(1280, 840)
        self.network = QNetworkAccessManager(self)
        self.base, self.token, self.role = '', '', ''
        self.pending, self.cameras = set(), []
        self.camera_list_pending = False
        self.generation = 0
        self.temp = tempfile.TemporaryDirectory(prefix='sentinel-playback-')
        self.video_path = None
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.live = QWidget()
        layout = QVBoxLayout(self.live)
        bar = QHBoxLayout()
        brand = QLabel('◈ SENTINEL   /   LIVE OPERATIONS')
        bar.addWidget(brand)
        bar.addStretch()
        for text, method in [('Add camera', self.add_camera), ('Allowed hosts', self.show_allowed_hosts), ('Refresh', self.load_cameras), ('Sign out', self.logout)]:
            b = QPushButton(text)
            b.clicked.connect(method)
            bar.addWidget(b)
        layout.addLayout(bar)
        self.status = QLabel('Connect to your private backend to begin.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.live_view = LiveView()
        self.live_view.view_changed.connect(self.poll_frames)
        self.live_view.feature_requested.connect(self.set_camera_feature)
        self.live_view.ptz_requested.connect(lambda cid, command: self.request('/cameras/'+cid+'/ptz', 'POST', command))
        layout.addWidget(self.live_view, 1)
        self.tabs.addTab(self.live, 'Live overview')
        self.recordings = QTableWidget(0, 4)
        self.recordings.setHorizontalHeaderLabels(['Camera', 'Created (local)', 'Size', 'Recording ID · double-click to play'])
        self.recordings.cellDoubleClicked.connect(self.play_recording)
        self.tabs.addTab(self.recordings, 'Recordings')
        self.events = QTableWidget(0, 4)
        self.events.setHorizontalHeaderLabels(['Camera', 'Type', 'Details', 'Created (local)'])
        self.tabs.addTab(self.events, 'Activity & alerts')
        self.player_widget = QWidget()
        pv = QVBoxLayout(self.player_widget)
        self.video = QVideoWidget()
        pv.addWidget(self.video)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        controls = QHBoxLayout()
        for label, fn in [('Play', self.player.play), ('Pause', self.player.pause), ('Stop', self.player.stop)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            controls.addWidget(b)
        pv.addLayout(controls)
        self.tabs.addTab(self.player_widget, 'Playback')
        self.settings_panel = SettingsPanel(self)
        self.settings_index = self.tabs.addTab(self.settings_panel, "Settings")
        self.tabs.setTabVisible(self.settings_index, False)
        self.tabs.currentChanged.connect(lambda index: self.settings_panel.load() if index == self.settings_index else None)
        self.logs_view=QPlainTextEdit();self.logs_view.setReadOnly(True)
        self.logs_index=self.tabs.addTab(self.logs_view,'System logs')
        self.tabs.setTabVisible(self.logs_index,False)
        tools=self.addToolBar('Tab actions');tools.setMovable(False)
        refresh=tools.addAction('Refresh current tab');refresh.triggered.connect(self.refresh_current_tab)
        diagnose=tools.addAction('Recording diagnostics');diagnose.triggered.connect(self.show_recording_diagnostics)
        clear=tools.addAction('Clear current tab data');clear.triggered.connect(self.clear_current_tab)
        self.devices_panel=DevicesPanel(self)
        self.devices_index=self.tabs.addTab(self.devices_panel,'Devices')
        self.tabs.setTabVisible(self.devices_index,False)
        self.tabs.currentChanged.connect(lambda i:self.devices_panel.load() if i==self.devices_index else None)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_frames)
        self.timer.start(350)
        self.metadata_timer = QTimer(self)
        self.metadata_timer.timeout.connect(self.load_metadata)
        self.metadata_timer.start(5000)
        self.tabs.currentChanged.connect(lambda index: self.poll_frames())
        QTimer.singleShot(0, self.login)

    def error(self, text):
        self.status.setText(text)
        self.statusBar().showMessage(text)

    def request(self, path, method='GET', data=None, done=None, binary=False, silent=False):
        request = QNetworkRequest(QUrl(self.base + '/api' + path))
        request.setTransferTimeout(5000 if path.endswith('/snapshot') else
                                   750000 if '/features' in path or '/finalize' in path or method == 'DELETE' else 60000 if path.startswith(('/maintenance','/recording-')) else 20000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
        request.setRawHeader(b'X-Sentinel-Client', b'1')
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, 'application/json')
        if self.token:
            request.setRawHeader(b'Authorization', ('Bearer '+self.token).encode())
        payload = json.dumps(data).encode() if data is not None else b''
        reply = self.network.sendCustomRequest(request, method.encode(), payload)
        version = self.generation
        def finished():
            raw = bytes(reply.readAll())
            ok = reply.error() == QNetworkReply.NetworkError.NoError
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            reply.deleteLater()
            if version != self.generation:
                return
            if not ok:
                if not silent:
                    try:
                        message = json.loads(raw).get('detail', 'Request failed')
                        if isinstance(message, dict):
                            message = message.get('message', 'Request failed')
                        if isinstance(message, list):
                            message = '; '.join(str(item.get('msg', 'Invalid value')) for item in message)
                    except Exception:
                        message = 'Connection or TLS error. Check server address and certificate.'
                    self.error(str(message))
                if status == 401 and self.token:
                    self.clear_live_session()
                    self.status.setText('Session expired. Sign out and sign in again.')
                if done:
                    done(None)
                return
            try:
                result = raw if binary else json.loads(raw)
            except Exception:
                self.error('Invalid server response')
                result = None
            if done:
                done(result)
        reply.finished.connect(finished)
        return reply

    def login(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Sign in to Sentinel')
        form = QFormLayout(dialog)
        server = QLineEdit(self.base or os.getenv('SENTINEL_SERVER_URL', 'http://127.0.0.1:8000'))
        username, password = QLineEdit(), QLineEdit()
        password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow('Backend URL (HTTPS for remote access)', server)
        form.addRow('Username', username)
        form.addRow('Password', password)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            # Copy plain data and clear the secret while the dialog still owns live widgets.
            # Never capture a dialog/QLineEdit in an asynchronous network callback.
            base = server.text().strip().rstrip('/')
            credentials = {'username': username.text(), 'password': password.text()}
            password.clear()
        finally:
            dialog.deleteLater()
        try:
            url = urlsplit(base)
            valid = (url.scheme in ('http', 'https') and url.hostname and not url.username
                     and not url.password and not url.path and not url.query and not url.fragment
                     and (url.scheme == 'https' or url.hostname in ('localhost', '127.0.0.1', '::1')))
        except ValueError:
            valid = False
        if not valid:
            credentials.clear()
            self.error('Use HTTPS; plain HTTP is permitted only on loopback for development.')
            return
        self.base = base
        try:
            self.request('/login', 'POST', credentials, self.signed_in)
        finally:
            credentials.clear()

    def signed_in(self, result):
        """Handles late login responses without referring to the disposed login dialog."""
        if result:
            self.token, self.role = result['token'], result['role']
            self.tabs.setTabVisible(self.settings_index, self.role == 'admin')
            self.tabs.setTabVisible(self.logs_index, self.role == 'admin')
            self.tabs.setTabVisible(self.devices_index, self.role == 'admin')
            self.status.setText('Signed in as '+result['username']+' · '+self.role)
            self.load_cameras()
            self.load_metadata()
        else:
            QTimer.singleShot(0, self.login)

    def clear_live_session(self):
        self.devices_panel.clear()
        self.tabs.setTabVisible(self.devices_index,False)
        self.logs_view.clear()
        self.tabs.setTabVisible(self.logs_index,False)
        self.settings_panel.clear()
        self.tabs.setTabVisible(self.settings_index, False)
        self.generation += 1
        self.token = ''
        self.pending.clear()
        self.cameras = []
        self.camera_list_pending = False
        self.live_view.reset()

    def logout(self):
        if self.token:
            self.request('/logout', 'POST')
        self.clear_live_session()
        self.player.stop()
        self.player.setSource(QUrl())
        self.recordings.setRowCount(0)
        self.events.setRowCount(0)
        self.login()

    def set_camera_feature(self, camera_id, key, value):
        self.request('/cameras/'+camera_id+'/features', 'PATCH', {key:value},
                     lambda result: self.load_cameras() if result else None)

    def load_cameras(self):
        if not self.token or self.camera_list_pending:
            return
        self.camera_list_pending = True
        def loaded(rows):
            self.camera_list_pending = False
            if rows is None:
                return
            self.cameras = rows
            self.live_view.set_cameras(rows, self.role)
        self.request('/cameras', done=loaded)

    def poll_frames(self):
        self.live_view.expire_frames()
        if not self.token or self.tabs.currentIndex() != 0 or self.isMinimized():
            return
        for camera_id in self.live_view.visible_camera_ids():
            if camera_id in self.pending:
                continue
            self.pending.add(camera_id)
            started = time.monotonic()
            def frame(raw, cid=camera_id, sent=started):
                self.pending.discard(cid)
                # Never retain a response for a removed camera, hidden grid page,
                # or one that sat in transit too long. No widget references are captured.
                if cid not in self.live_view.visible_camera_ids():
                    return
                pix = QPixmap()
                if raw and time.monotonic()-sent < 10 and pix.loadFromData(raw):
                    self.live_view.update_frame(cid, pix)
                else:
                    self.live_view.update_frame(cid, None)
            self.request('/cameras/'+camera_id+'/snapshot', done=frame, binary=True, silent=True)

    def load_metadata(self):
        if not self.token:
            return
        self.load_cameras()
        from datetime import datetime
        names = {c['id']:c['name'] for c in self.cameras}
        def populate(table, rows, recordings=False):
            if rows is None:
                return
            table.setRowCount(len(rows))
            for index, r in enumerate(rows):
                date = datetime.fromtimestamp(r['created']).strftime('%Y-%m-%d %H:%M:%S')
                values = ([names.get(r['camera_id'],r['camera_id']), date, f"{r['size']/1e6:.1f} MB",r['id']]
                    if recordings else [names.get(r['camera_id'],r['camera_id']),r['kind'],r['details'],date])
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    table.setItem(index,col,item)
            table.resizeColumnsToContents()
        self.request('/recordings', done=lambda r:populate(self.recordings,r,True))
        self.request('/events', done=lambda r:populate(self.events,r))

    def play_recording(self, row, column):
        recording_id = self.recordings.item(row,3).text()
        self.status.setText('Downloading selected segment for local playback…')
        def downloaded(raw):
            if not raw:
                return
            self.player.stop()
            self.player.setSource(QUrl())
            path = Path(self.temp.name) / (recording_id+'.mp4')
            path.write_bytes(raw)
            path.chmod(0o600)
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.tabs.setCurrentWidget(self.player_widget)
            self.player.play()
            self.status.setText('Playing selected recording. Temporary local copy removed on normal exit.')
        self.request('/recordings/'+recording_id+'/video', done=downloaded, binary=True)

    def refresh_current_tab(self):
        if not self.token:return
        current=self.tabs.currentWidget()
        if current is self.devices_panel:
            self.devices_panel.load()
        elif current is self.settings_panel:
            if self.settings_panel.loaded:
                answer=QMessageBox.question(self,'Reload Settings?','Discard unsaved edits and reload shared settings?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:return
            self.settings_panel.load()
        elif current is self.logs_view:
            self.request('/logs',done=lambda rows:self.logs_view.setPlainText('\n'.join(json.dumps(row,ensure_ascii=False) for row in rows)) if rows is not None else None)
        else:
            self.load_metadata();self.poll_frames()
            self.statusBar().showMessage('Refreshing cameras and library. Playback is not interrupted.',5000)

    def clear_current_tab(self):
        current=self.tabs.currentWidget()
        kind='recordings' if current is self.recordings else 'events' if current is self.events else 'logs' if current is self.logs_view else None
        if kind:self.clear_data(kind)
        else:self.error('Use Settings for separate data-clearing actions. Live view and playback are not data stores.')

    def clear_data(self,kind):
        if self.role!='admin' or not self.token:
            self.error('Administrator access required');return
        phrases={'logs':'CLEAR LOGS','events':'CLEAR ACTIVITY','recordings':'DELETE RECORDINGS'}
        phrase=phrases[kind]
        text,ok=QInputDialog.getText(self,'Confirm irreversible action',
            'This permanently clears '+kind+'. Audit history stays intact. Running cameras continue; new data may appear.\nType '+phrase+' to confirm:')
        if not ok or text!=phrase:return
        def done(result):
            if result:
                message=result['message']+' Deleted: '+str(result['deleted'])+'; failed: '+str(result['failed'])
                QMessageBox.information(self,'Maintenance result',message)
                self.load_metadata()
                if kind=='logs':self.request('/logs',done=lambda rows:self.logs_view.setPlainText('\n'.join(json.dumps(r) for r in rows)) if rows is not None else None)
        self.request('/maintenance/'+kind,'POST',{'confirmation':phrase},done)

    def show_recording_diagnostics(self):
        if self.role!='admin' or not self.token:
            self.error('Administrator access required');return
        def done(result):
            if result:
                text=json.dumps(result,indent=2,ensure_ascii=False)
                self.settings_panel.diagnostics.setPlainText(text)
                dialog=QDialog(self);dialog.setWindowTitle('Recording diagnostics');dialog.resize(850,650)
                layout=QVBoxLayout(dialog);view=QPlainTextEdit();view.setReadOnly(True);view.setPlainText(text);layout.addWidget(view)
                test=QPushButton('Run synthetic recording self-test');test.clicked.connect(self.test_recording);layout.addWidget(test)
                for camera in result['cameras']:
                    if camera['enabled']:
                        button=QPushButton('Finalize segment / reconnect: '+camera['name'])
                        button.clicked.connect(lambda checked=False,cid=camera['id']:self.finalize_camera(cid));layout.addWidget(button)
                close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);close.rejected.connect(dialog.reject);layout.addWidget(close)
                try:dialog.exec()
                finally:dialog.deleteLater()
        self.request('/recording-diagnostics',done=done)

    def test_recording(self):
        if self.role!='admin' or not self.token:return
        self.request('/recording-self-test','POST',done=lambda r:QMessageBox.information(self,'Recording self-test',r['message']) if r else None)

    def finalize_camera(self,camera_id):
        answer=QMessageBox.question(self,'Finalize and reconnect?','Briefly interrupt this camera to finish its current recording segment and reconnect?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer==QMessageBox.StandardButton.Yes:
            self.request('/cameras/'+camera_id+'/finalize','POST',done=lambda r:QMessageBox.information(self,'Finalize request',r['message']) if r else None)

    def add_camera(self):
        if self.role != "admin" or not self.token:
            self.error("Administrator access required"); return
        self.request("/camera-defaults", done=lambda result: self.open_camera_form(result) if result is not None else None)

    def open_camera_form(self, defaults):
        if self.role != 'admin' or not self.token:
            self.error('Administrator access required')
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Add IP camera or server webcam')
        form = QFormLayout(dialog)
        fields = {}
        for key, title, default in [('name','Name',''),('rtsp_url','RTSP URL (optional full link)',''),('host','Camera IP (if no URL)',''),('path','RTSP path','/Streaming/Channels/102'),('username','Camera username',''),('password','Camera password','')]:
            entry = QLineEdit(default)
            entry.setObjectName('camera_'+key)
            if key in ('password', 'rtsp_url'):
                entry.setEchoMode(QLineEdit.EchoMode.Password)
            if key=='path':entry.setText(defaults.get('path','/Streaming/Channels/102'))
            fields[key] = entry
            form.addRow(title,entry)
        show_url = QCheckBox('Show RTSP URL')
        show_url.toggled.connect(lambda checked: fields['rtsp_url'].setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password))
        form.addRow(show_url)
        kind = QComboBox()
        kind.addItems(['ip','usb'])
        form.addRow('Type',kind)
        numbers = {}
        for key,title,default,maxval in [('port','RTSP port',554,65535),('onvif_port','ONVIF port',80,65535),('usb_index','Server USB index',0,15)]:
            spin = QSpinBox()
            spin.setRange(0 if key=='usb_index' else 1,maxval)
            spin.setValue(defaults.get(key,default))
            numbers[key] = spin
            form.addRow(title,spin)
        fps=QSpinBox();fps.setRange(1,20);fps.setValue(defaults.get('fps',8));numbers['fps']=fps;form.addRow('Processing / recording FPS',fps)
        threshold=QDoubleSpinBox();threshold.setDecimals(3);threshold.setRange(.001,1);threshold.setSingleStep(.005);threshold.setValue(defaults.get('motion_threshold',.025));numbers['motion_threshold']=threshold;form.addRow('Motion threshold (fraction)',threshold)
        checks = {}
        for key in ['recording','motion','ai']:
            cb = QCheckBox()
            cb.setChecked(defaults.get(key, key == 'motion'))
            checks[key] = cb
            form.addRow(key.title(),cb)
        hint = QLabel('Paste a full rtsp:// link or fill IP/port/path. Embedded URL credentials override separate credentials.\nNew hostnames and public IPs will ask for your approval. USB webcams must be on the backend host.')
        hint.setWordWrap(True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                data = {k:v.text() for k,v in fields.items()}
                data.update({k:v.value() for k,v in numbers.items()})
                data.update({k:v.isChecked() for k,v in checks.items()})
                data['kind'] = kind.currentText()
                fields['rtsp_url'].clear()
                fields['password'].clear()
                self.enroll_camera(data)
        finally:
            dialog.deleteLater()

    def enroll_camera(self, data):
        """Check -> explicit approval if needed -> persist destination -> enroll camera."""
        if self.role != 'admin' or not self.token:
            self.error('Administrator access required')
            return
        generation = self.generation
        def create_camera():
            if generation != self.generation or not self.token:
                data.clear()
                return
            self.request('/cameras', 'POST', data, lambda result: self.load_cameras() if result else None)
            data.clear()
        def checked(result):
            if result is None:
                data.clear()
                return
            if not result.get('approval_required'):
                create_camera()
                return
            target, port = result['target'], result['port']
            text = (f'Allow this backend to connect to {target} on RTSP port {port}?\n\n'
                    'Approve only cameras or stream providers you trust and are authorized to use. '
                    'Only this exact host/IP and port will be saved, and the approval will survive restarts.\n\n'
                    'The camera password and URL token are not stored in the approval list. '
                    'Approval does not bypass the provider’s login/token requirements.')
            answer = QMessageBox.question(self, 'Approve camera destination?', text,
                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                       QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes or generation != self.generation or not self.token:
                data.clear()
                self.error('Camera enrollment cancelled; no new destination was approved.')
                return
            def approved(response):
                if response is not None:
                    create_camera()
                else:
                    data.clear()
            self.request('/camera-targets/approve', 'POST',
                         {'target':target, 'port':port, 'confirmed':True}, approved)
        self.request('/camera-targets/check', 'POST', data, checked)

    def approve_host(self):
        if self.role != 'admin' or not self.token:return
        dialog=QDialog(self);dialog.setWindowTitle('Approve exact camera destination')
        form=QFormLayout(dialog);host=QLineEdit();port=QSpinBox();port.setRange(1,65535);port.setValue(554)
        form.addRow('Hostname / IP only (not a URL)',host);form.addRow('RTSP port',port)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            target=host.text().strip();number=port.value()
        finally:dialog.deleteLater()
        def checked(result):
            if result is None:return
            answer=QMessageBox.question(self,'Approve host / IP?',
                'Allow '+result['target']+' on RTSP port '+str(result['port'])+'? Approve only destinations you trust and are authorized to access.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer==QMessageBox.StandardButton.Yes:
                self.request('/camera-targets/approve','POST',{'target':result['target'],'port':result['port'],'confirmed':True},
                    lambda r:self.show_allowed_hosts() if r else None)
        self.request('/camera-targets/check','POST',{'name':'Approval check','host':target,'port':number},checked)

    def show_allowed_hosts(self):
        if self.role != 'admin' or not self.token:
            self.error('Administrator access required')
            return
        def loaded(result):
            if result is None:
                return
            dialog = QDialog(self)
            dialog.setWindowTitle('Allowed camera hosts and IPs')
            dialog.resize(780, 440)
            layout = QVBoxLayout(dialog)
            hint = QLabel('Saved approvals are exact host/IP + RTSP port pairs. Forgetting an approval affects future '
                          'enrollment only; existing cameras keep running. Environment/network rules remain in effect.')
            hint.setWordWrap(True); layout.addWidget(hint)
            table = QTableWidget(len(result['saved']), 3)
            table.setHorizontalHeaderLabels(['Host / IP', 'RTSP port', 'Approved by'])
            for i, row in enumerate(result['saved']):
                for col, value in enumerate((row['target'], str(row['port']), row['approved_by'])):
                    item = QTableWidgetItem(value)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    table.setItem(i,col,item)
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
            table.resizeColumnsToContents(); layout.addWidget(table)
            configured = QLabel('Configured hosts: '+(', '.join(result['configured_hosts']) or 'None')+
                                '\nConfigured networks: '+', '.join(result['configured_networks']))
            configured.setTextFormat(Qt.TextFormat.PlainText); configured.setWordWrap(True)
            layout.addWidget(configured)
            selected = []
            button = QPushButton('Forget selected approval')
            def select_for_removal():
                row = table.currentRow()
                if row < 0:
                    return
                selected.append(dict(result['saved'][row]))
                dialog.accept()
            button.clicked.connect(select_for_removal); layout.addWidget(button)
            close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            close.rejected.connect(dialog.reject); layout.addWidget(close)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
            # Copy-only selection; asynchronous callbacks never touch the disposed table/dialog.
            if selected:
                row = selected[0]
                answer = QMessageBox.question(self,'Forget saved approval?',
                           'Forget '+row['target']+':'+str(row['port'])+' for future enrollment? Existing cameras will not be stopped.',
                           QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
                if answer == QMessageBox.StandardButton.Yes:
                    self.request('/camera-targets/'+row['id'],'DELETE',done=lambda r:self.show_allowed_hosts() if r else None)
        self.request('/camera-targets',done=loaded)

    def closeEvent(self,event):
        self.player.stop()
        self.player.setSource(QUrl())
        self.temp.cleanup()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet('''QWidget {background:#101820;color:#e5ecf2;font-size:13px;}
        QPushButton {background:#1c3540;border:1px solid #34505a;padding:9px;border-radius:5px;}
        QPushButton:hover {border-color:#61dfc1;} QLineEdit,QComboBox,QSpinBox {padding:8px;background:#182530;}
        QTabBar::tab {padding:14px;} QTabBar::tab:selected {color:#61dfc1;}
        QHeaderView::section {background:#1c2a38;padding:10px;}''')
    window = Client()
    window.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
