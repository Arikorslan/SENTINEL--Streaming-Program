"""Sentinel desktop client: main window, session handling and live video.

Responsibilities are split across modules:

* ``network``        request building, timeouts, error text, backend URL rules
* ``dialogs``        modal dialogs (login, add camera, hosts, text viewer)
* ``camera_admin``   camera enrollment and host approvals (admin)
* ``maintenance``    data clearing, recording diagnostics and self-test (admin)
* ``library``        recordings/activity tables and local playback
* ``live_view``      camera grid and full view
* ``streams``        live MJPEG streams (snapshot polling fallback)
* ``settings_panel`` / ``devices_panel``  admin tabs

All network calls are asynchronous. Replies that arrive after sign-out are discarded via
``generation``, and no callback keeps a reference to a closed dialog.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QCloseEvent, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import library
from .camera_admin import CameraAdmin
from .devices_panel import DevicesPanel
from .dialogs import ask_login, ask_yes_no
from .live_view import LiveView
from .maintenance import Maintenance
from .network import build_request, error_message, valid_backend_url
from .settings_panel import SettingsPanel
from .streams import LiveStreams
from .theme import STYLESHEET

FRAME_POLL_MS = 350
METADATA_POLL_MS = 5_000
MAX_FRAME_AGE_SECONDS = 10
DEFAULT_BACKEND = "http://127.0.0.1:8000"
RECORDING_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

Done = Callable[[Any], object] | None


class Client(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Sentinel · Camera operations")
        self.resize(1280, 840)
        self.network = QNetworkAccessManager(self)
        self.base, self.token, self.role = "", "", ""
        self.pending: set[str] = set()  # cameras with a snapshot request in flight
        self.streams = LiveStreams(self.network, self)
        self.streams.frame.connect(self._show_stream_frame)
        self.streams.unauthorized.connect(lambda: self._request_failed(b"", 401, True))
        self.cameras: list[dict] = []
        self.camera_list_pending = False
        self.generation = 0  # bumped on sign-out so late replies are ignored
        self.camera_admin = CameraAdmin(self)
        self.maintenance = Maintenance(self)

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self._build_live_tab()
        self._build_library_tabs()
        self._build_admin_tabs()
        self._build_toolbar()
        self._start_timers()
        QTimer.singleShot(0, self.login)

    # ---- Construction --------------------------------------------------------------------------

    def _build_live_tab(self) -> None:
        self.live = QWidget()
        layout = QVBoxLayout(self.live)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("◈ SENTINEL   /   LIVE OPERATIONS"))
        bar.addStretch()
        for text, slot in [
            ("Add camera", self.add_camera),
            ("Allowed hosts", self.show_allowed_hosts),
            ("Refresh", self.load_cameras),
            ("Sign out", self.logout),
        ]:
            button = QPushButton(text)
            button.clicked.connect(slot)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.status = QLabel("Connect to your private backend to begin.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.live_view = LiveView()
        self.live_view.view_changed.connect(self.poll_frames)
        self.live_view.feature_requested.connect(self.set_camera_feature)
        self.live_view.ptz_requested.connect(
            lambda camera_id, command: self.request(f"/cameras/{camera_id}/ptz", "POST", command)
        )
        layout.addWidget(self.live_view, 1)
        self.tabs.addTab(self.live, "Live overview")

    def _build_library_tabs(self) -> None:
        self.recordings = library.recordings_table()
        self.recordings.cellDoubleClicked.connect(self.play_recording)
        self.tabs.addTab(self.recordings, "Recordings")
        self.events = library.events_table()
        # "&&" shows a literal "&"; a single "&" would be consumed as a keyboard mnemonic.
        self.tabs.addTab(self.events, "Activity && alerts")
        self.playback = library.PlaybackPanel(self)
        self.player_widget = self.playback
        self.player = self.playback.player
        self.temp = self.playback.temp
        self.tabs.addTab(self.playback, "Playback")

    def _admin_tab(self, widget: QWidget, title: str) -> int:
        index = self.tabs.addTab(widget, title)
        self.tabs.setTabVisible(index, False)
        return index

    def _build_admin_tabs(self) -> None:
        self.settings_panel = SettingsPanel(self)
        self.settings_index = self._admin_tab(self.settings_panel, "Settings")
        self.logs_view = QPlainTextEdit()
        self.logs_view.setReadOnly(True)
        self.logs_index = self._admin_tab(self.logs_view, "System logs")
        self.devices_panel = DevicesPanel(self)
        self.devices_index = self._admin_tab(self.devices_panel, "Devices")
        self.tabs.currentChanged.connect(self._tab_opened)

    def _build_toolbar(self) -> None:
        tools = self.addToolBar("Tab actions")
        tools.setMovable(False)
        for label, slot in [
            ("Refresh current tab", self.refresh_current_tab),
            ("Recording diagnostics", self.show_recording_diagnostics),
            ("Clear current tab data", self.clear_current_tab),
        ]:
            tools.addAction(label).triggered.connect(slot)

    def _start_timers(self) -> None:
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_frames)
        self.timer.start(FRAME_POLL_MS)
        self.metadata_timer = QTimer(self)
        self.metadata_timer.timeout.connect(self.load_metadata)
        self.metadata_timer.start(METADATA_POLL_MS)

    def _tab_opened(self, index: int) -> None:
        if index == self.settings_index:
            self.settings_panel.load()
        elif index == self.devices_index:
            self.devices_panel.load()
        self.poll_frames()

    # ---- Networking ----------------------------------------------------------------------------

    def error(self, text: str) -> None:
        self.status.setText(text)
        self.statusBar().showMessage(text)

    def require_admin(self) -> bool:
        if self.role == "admin" and self.token:
            return True
        self.error("Administrator access required")
        return False

    def request(
        self,
        path: str,
        method: str = "GET",
        data: Any = None,
        done: Done = None,
        binary: bool = False,
        silent: bool = False,
    ) -> QNetworkReply:
        """Send an API request; ``done`` receives parsed JSON/bytes, or None on failure."""
        request = build_request(self.base, self.token, path, method)
        payload = json.dumps(data).encode() if data is not None else b""
        reply = self.network.sendCustomRequest(request, method.encode(), payload)
        if reply is None:
            raise RuntimeError("Qt could not create a network request")
        version = self.generation

        def finished() -> None:
            raw = reply.readAll().data()
            ok = reply.error() == QNetworkReply.NetworkError.NoError
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            reply.deleteLater()
            if version != self.generation:
                return
            if not ok:
                self._request_failed(raw, status, silent)
                if done:
                    done(None)
                return
            try:
                result = raw if binary else json.loads(raw)
            except ValueError:
                self.error("Invalid server response")
                result = None
            if done:
                done(result)

        reply.finished.connect(finished)
        return reply

    def _request_failed(self, raw: bytes, status: int | None, silent: bool) -> None:
        if not silent:
            self.error(error_message(raw))
        if status == 401 and self.token:
            self.clear_live_session()
            self.status.setText("Session expired. Sign out and sign in again.")

    # ---- Session -------------------------------------------------------------------------------

    def login(self) -> None:
        answer = ask_login(self, self.base or os.getenv("SENTINEL_SERVER_URL", DEFAULT_BACKEND))
        if answer is None:
            return
        base, credentials = answer
        try:
            if not valid_backend_url(base):
                self.error("Use HTTPS; plain HTTP is permitted only on loopback for development.")
                return
            self.base = base
            self.request("/login", "POST", credentials, self.signed_in)
        finally:
            credentials.clear()

    def signed_in(self, result: dict | None) -> None:
        """Handle a (possibly late) login reply without touching the closed login dialog."""
        if not result:
            QTimer.singleShot(0, self.login)
            return
        self.token, self.role = result["token"], result["role"]
        admin = self.role == "admin"
        for index in (self.settings_index, self.logs_index, self.devices_index):
            self.tabs.setTabVisible(index, admin)
        self.status.setText(f"Signed in as {result['username']} · {self.role}")
        self.load_cameras()
        self.load_metadata()

    def clear_live_session(self) -> None:
        """Forget the session and every piece of private data shown in the window."""
        self.devices_panel.clear()
        self.logs_view.clear()
        self.settings_panel.clear()
        for index in (self.settings_index, self.logs_index, self.devices_index):
            self.tabs.setTabVisible(index, False)
        self.generation += 1
        self.token = ""
        self.streams.reset()
        self.pending.clear()
        self.cameras = []
        self.camera_list_pending = False
        self.live_view.reset()

    def logout(self) -> None:
        if self.token:
            self.request("/logout", "POST")
        self.clear_live_session()
        self.playback.stop()
        self.recordings.setRowCount(0)
        self.events.setRowCount(0)
        self.login()

    # ---- Live view -----------------------------------------------------------------------------

    def set_camera_feature(self, camera_id: str, key: str, value: bool) -> None:
        self.request(
            f"/cameras/{camera_id}/features",
            "PATCH",
            {key: value},
            lambda result: self.load_cameras() if result else None,
        )

    def load_cameras(self) -> None:
        if not self.token or self.camera_list_pending:
            return
        self.camera_list_pending = True

        def loaded(rows: list[dict[str, Any]]) -> None:
            self.camera_list_pending = False
            if rows is not None:
                self.cameras = rows
                self.live_view.set_cameras(rows, self.role)

        self.request("/cameras", done=loaded)

    def poll_frames(self) -> None:
        """Stream visible cameras; poll snapshots only for cameras that cannot stream.

        Called on a timer and whenever the visible set changes. Hidden or minimized views
        close their streams so no bandwidth is used for video nobody sees.
        """
        self.live_view.expire_frames()
        if not self.token or self.tabs.currentIndex() != 0 or self.isMinimized():
            self.streams.stop_all()
            return
        visible = [str(camera_id) for camera_id in self.live_view.visible_camera_ids()]
        for camera_id in self.streams.sync(self.base, self.token, visible):
            if camera_id in self.pending:
                continue
            self.pending.add(camera_id)
            self.request(
                f"/cameras/{camera_id}/snapshot",
                done=self._frame_handler(camera_id, time.monotonic()),
                binary=True,
                silent=True,
            )

    def _show_stream_frame(self, camera_id: str, raw: bytes) -> None:
        if camera_id not in self.live_view.visible_camera_ids():
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(raw):
            self.live_view.update_frame(camera_id, pixmap)

    def _frame_handler(self, camera_id: str, sent: float) -> Callable[[bytes | None], None]:
        def show(raw: bytes | None) -> None:
            self.pending.discard(camera_id)
            # Drop replies for removed/hidden cameras or ones that were in transit too long.
            if camera_id not in self.live_view.visible_camera_ids():
                return
            pixmap = QPixmap()
            fresh = time.monotonic() - sent < MAX_FRAME_AGE_SECONDS
            if raw and fresh and pixmap.loadFromData(raw):
                self.live_view.update_frame(camera_id, pixmap)
            else:
                self.live_view.update_frame(camera_id, None)

        return show

    # ---- Library -------------------------------------------------------------------------------

    def load_metadata(self) -> None:
        if not self.token:
            return
        self.load_cameras()
        names = {camera["id"]: camera["name"] for camera in self.cameras}
        self.request(
            "/recordings",
            done=lambda rows: (
                library.show_recordings(self.recordings, rows, names) if rows is not None else None
            ),
        )
        self.request(
            "/events",
            done=lambda rows: (
                library.show_events(self.events, rows, names) if rows is not None else None
            ),
        )

    def play_recording(self, row: int, _column: int) -> None:
        item = self.recordings.item(row, library.RECORDING_ID_COLUMN)
        if item is None:
            return
        recording_id = item.text()
        if not RECORDING_ID.fullmatch(recording_id):
            self.error("Invalid recording identifier")
            return
        self.status.setText("Downloading selected segment for local playback…")

        def downloaded(raw: bytes | None) -> None:
            if not raw:
                return
            self.playback.play_bytes(recording_id, raw)
            self.tabs.setCurrentWidget(self.playback)
            self.status.setText(
                "Playing selected recording. Temporary local copy removed on normal exit."
            )

        self.request(f"/recordings/{recording_id}/video", done=downloaded, binary=True)

    def load_logs(self) -> None:
        def show(rows: list[dict[str, Any]]) -> None:
            if rows is not None:
                self.logs_view.setPlainText(
                    "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
                )

        self.request("/logs", done=show)

    # ---- Toolbar -------------------------------------------------------------------------------

    def refresh_current_tab(self) -> None:
        if not self.token:
            return
        current = self.tabs.currentWidget()
        if current is self.devices_panel:
            self.devices_panel.load()
        elif current is self.settings_panel:
            question = "Discard unsaved edits and reload shared settings?"
            if self.settings_panel.loaded and not ask_yes_no(self, "Reload Settings?", question):
                return
            self.settings_panel.load()
        elif current is self.logs_view:
            self.load_logs()
        else:
            self.load_metadata()
            self.poll_frames()
            self.statusBar().showMessage(
                "Refreshing cameras and library. Playback is not interrupted.", 5000
            )

    def clear_current_tab(self) -> None:
        kinds = {
            id(self.recordings): "recordings",
            id(self.events): "events",
            id(self.logs_view): "logs",
        }
        kind = kinds.get(id(self.tabs.currentWidget()))
        if kind:
            self.clear_data(kind)
        else:
            self.error(
                "Use Settings for separate data-clearing actions. "
                "Live view and playback are not data stores."
            )

    # ---- Admin workflows (implemented in camera_admin / maintenance) ---------------------------

    def add_camera(self) -> None:
        self.camera_admin.add_camera()

    def open_camera_form(self, defaults: dict) -> None:
        self.camera_admin.open_camera_form(defaults)

    def enroll_camera(self, data: dict) -> None:
        self.camera_admin.enroll_camera(data)

    def approve_host(self) -> None:
        self.camera_admin.approve_host()

    def show_allowed_hosts(self) -> None:
        self.camera_admin.show_allowed_hosts()

    def clear_data(self, kind: str) -> None:
        self.maintenance.clear_data(kind)

    def show_recording_diagnostics(self) -> None:
        self.maintenance.show_recording_diagnostics()

    def test_recording(self) -> None:
        self.maintenance.test_recording()

    def finalize_camera(self, camera_id: str) -> None:
        self.maintenance.finalize_camera(camera_id)

    def closeEvent(self, event: QCloseEvent | None) -> None:  # noqa: N802 - Qt override
        self.playback.cleanup()
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    window = Client()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
