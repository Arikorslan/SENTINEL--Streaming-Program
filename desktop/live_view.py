"""Four-slot live camera wall and single-camera view; no networking in these widgets."""

import time
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import (
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .camera_tile import CameraCanvas, CameraTile

__all__ = ["CameraCanvas", "CameraTile", "LiveView"]


class LiveView(QWidget):
    view_changed = pyqtSignal()
    feature_requested = pyqtSignal(str, str, bool)
    ptz_requested = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cameras: list[dict[str, Any]] = []
        self.role = "viewer"
        self.page_index = 0
        self.selected_id: str | None = None  # camera shown in full view, if any
        # One pixmap per enrolled camera, with the monotonic time it was received.
        self.frames: dict[str, tuple[QPixmap, float]] = {}
        self.stack = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.stack)
        self.grid_page = QWidget()
        grid_layout = QVBoxLayout(self.grid_page)
        grid_layout.setContentsMargins(0, 0, 0, 0)
        navigation = QHBoxLayout()
        self.page_label = QLabel()
        self.previous_button = QPushButton("‹ Previous grid")
        self.next_button = QPushButton("Next grid ›")
        for button in (self.previous_button, self.next_button):
            button.setStyleSheet(
                "QPushButton:disabled {color:#506477;background:#101820;border:1px solid #233443;}"
            )
        self.previous_button.clicked.connect(lambda: self.change_page(-1))
        self.next_button.clicked.connect(lambda: self.change_page(1))
        navigation.addWidget(self.page_label, 1)
        navigation.addWidget(self.previous_button)
        navigation.addWidget(self.next_button)
        grid_layout.addLayout(navigation)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.tiles = []
        for index in range(4):
            tile = CameraTile(index + 1)
            tile.setObjectName("cameraTile")
            tile.selected.connect(self.open_camera)
            self.grid.addWidget(tile, index // 2, index % 2)
            self.tiles.append(tile)
        for index in range(2):
            self.grid.setRowStretch(index, 1)
            self.grid.setColumnStretch(index, 1)
        grid_layout.addLayout(self.grid, 1)
        self.stack.addWidget(self.grid_page)

        self.detail_page = QWidget()
        detail_layout = QVBoxLayout(self.detail_page)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_bar = QHBoxLayout()
        self.back_button = QPushButton("← Back to grid  ·  Esc")
        self.back_button.clicked.connect(self.back_to_grid)
        self.detail_title = QLabel()
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        detail_bar.addWidget(self.back_button)
        detail_bar.addWidget(self.detail_title, 1)
        detail_layout.addLayout(detail_bar)
        self.detail_canvas = CameraCanvas()
        self.detail_canvas.setCursor(Qt.CursorShape.ArrowCursor)
        detail_layout.addWidget(self.detail_canvas, 1)
        self.detail_meta = QLabel()
        self.detail_meta.setTextFormat(Qt.TextFormat.PlainText)
        detail_layout.addWidget(self.detail_meta)
        self.controls = QWidget()
        control_layout = QHBoxLayout(self.controls)
        control_layout.setContentsMargins(0, 0, 0, 0)
        self.feature_buttons = {}
        for key, title in [("recording", "Record"), ("motion", "Motion"), ("ai", "AI")]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, k=key: self.toggle_feature(k))
            self.feature_buttons[key] = button
            control_layout.addWidget(button)
        self.ptz_controls = QWidget()
        ptz_layout = QHBoxLayout(self.ptz_controls)
        ptz_layout.setContentsMargins(0, 0, 0, 0)
        for title, command in [
            ("←", {"x": -0.4}),
            ("↑", {"y": 0.4}),
            ("↓", {"y": -0.4}),
            ("→", {"x": 0.4}),
            ("+", {"zoom": 0.3}),
            ("−", {"zoom": -0.3}),
            ("Stop", {}),
        ]:
            button = QPushButton(title)
            button.setToolTip("ONVIF PTZ " + title)
            button.clicked.connect(lambda checked=False, cmd=command: self.move_camera(cmd))
            ptz_layout.addWidget(button)
        control_layout.addWidget(self.ptz_controls)
        detail_layout.addWidget(self.controls)
        self.stack.addWidget(self.detail_page)
        self.escape = QShortcut(QKeySequence("Escape"), self)
        self.escape.setContext(Qt.ShortcutContext.WindowShortcut)
        self.escape.activated.connect(self.back_to_grid)
        self.render_grid()

    @property
    def page_count(self) -> int:
        return max(1, (len(self.cameras) + 3) // 4)

    def current_camera(self) -> dict[str, Any] | None:
        return next((camera for camera in self.cameras if camera["id"] == self.selected_id), None)

    def visible_camera_ids(self) -> list[Any]:
        if self.selected_id:
            return [self.selected_id]
        return [
            camera["id"] for camera in self.cameras[self.page_index * 4 : self.page_index * 4 + 4]
        ]

    def set_cameras(self, cameras: list[dict[str, Any] | Any], role: str = "viewer") -> None:
        self.cameras = list(cameras)
        self.role = role
        ids = {camera["id"] for camera in self.cameras}
        self.frames = {key: value for key, value in self.frames.items() if key in ids}
        self.page_index = min(self.page_index, self.page_count - 1)
        if self.selected_id not in ids:
            self.selected_id = None
            self.stack.setCurrentWidget(self.grid_page)
        self.expire_frames()
        self.render_grid()
        if self.selected_id:
            self.render_detail()
        self.view_changed.emit()

    def render_grid(self) -> None:
        start = self.page_index * 4
        cameras = self.cameras[start : start + 4]
        count = len(self.cameras)
        self.page_label.setText(
            f"2 × 2 CAMERA WALL   ·   Grid {self.page_index+1} of {self.page_count}   ·   {count}"
            " camera(s)"
        )
        self.previous_button.setEnabled(self.page_index > 0)
        self.next_button.setEnabled(self.page_index + 1 < self.page_count)
        for index, tile in enumerate(self.tiles):
            tile.slot = start + index + 1
            camera = cameras[index] if index < len(cameras) else None
            tile.set_camera(camera)
            frame = self.frames.get(camera["id"]) if camera else None
            tile.set_frame(frame[0] if frame else None)

    def change_page(self, delta: int) -> None:
        page = max(0, min(self.page_count - 1, self.page_index + delta))
        if page == self.page_index:
            return
        self.page_index = page
        self.selected_id = None
        self.stack.setCurrentWidget(self.grid_page)
        self.expire_frames()
        self.render_grid()
        self.view_changed.emit()

    def open_camera(self, camera_id: str) -> None:
        if not any(camera["id"] == camera_id for camera in self.cameras):
            return
        self.selected_id = camera_id
        self.expire_frames()
        self.render_detail()
        self.stack.setCurrentWidget(self.detail_page)
        self.back_button.setFocus()
        self.view_changed.emit()

    def render_detail(self) -> None:
        camera = self.current_camera()
        if not camera:
            return
        self.detail_title.setText(camera["name"])
        self.detail_canvas.set_camera(camera)
        self.detail_canvas.setCursor(Qt.CursorShape.ArrowCursor)
        frame = self.frames.get(camera["id"])
        self.detail_canvas.set_frame(frame[0] if frame else None)
        self.detail_meta.setText(
            "Recording: "
            + camera.get("recording_status", "off")
            + "   ·   AI: "
            + camera.get("ai_status", "unavailable")
            + "   ·   Live preview uses the configured backend substream"
        )
        can_control = self.role in ("admin", "operator")
        self.controls.setVisible(can_control)
        self.ptz_controls.setVisible(can_control and camera.get("kind") == "ip")
        for key, title in [("recording", "Record"), ("motion", "Motion"), ("ai", "AI")]:
            self.feature_buttons[key].setText(title + (" ON" if camera.get(key) else " OFF"))

    def back_to_grid(self) -> None:
        self.selected_id = None
        self.detail_canvas.set_camera(None)
        self.stack.setCurrentWidget(self.grid_page)
        self.expire_frames()
        self.render_grid()
        self.view_changed.emit()

    def update_frame(self, camera_id: str, pixmap: QPixmap | None) -> None:
        if not any(camera["id"] == camera_id for camera in self.cameras):
            return
        if pixmap is None or pixmap.isNull():
            self.frames.pop(camera_id, None)
        else:
            self.frames[camera_id] = (QPixmap(pixmap), time.monotonic())
        for tile in self.tiles:
            if tile.canvas.camera_id == camera_id:
                tile.set_frame(pixmap)
        if self.selected_id == camera_id:
            self.detail_canvas.set_frame(pixmap)

    def expire_frames(self, max_age: int = 10) -> None:
        now = time.monotonic()
        for camera_id, (_, received) in list(self.frames.items()):
            if now - received > max_age:
                self.update_frame(camera_id, None)

    def toggle_feature(self, key: str) -> None:
        camera = self.current_camera()
        if camera and self.role in ("admin", "operator"):
            self.feature_requested.emit(camera["id"], key, not camera.get(key, False))

    def move_camera(self, command: dict[str, float]) -> None:
        camera = self.current_camera()
        if camera and camera.get("kind") == "ip" and self.role in ("admin", "operator"):
            self.ptz_requested.emit(camera["id"], command)

    def reset(self) -> None:
        self.frames.clear()
        self.page_index = 0
        self.selected_id = None
        self.detail_canvas.set_camera(None)
        self.set_cameras([], role="viewer")
