"""Camera picture widgets: the scaled canvas and the grid tile with its status badge."""

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class CameraCanvas(QWidget):
    activated = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.camera_id = None
        self.pixmap = QPixmap()
        self.message = "No camera assigned to this slot"
        self.setMinimumSize(180, 110)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Unavailable camera slot")

    def set_camera(self, camera: dict[str, Any] | None) -> None:
        camera_id = camera["id"] if camera else None
        if camera_id != self.camera_id:
            self.pixmap = QPixmap()
        self.camera_id = camera_id
        self.message = (
            "No recent video · check source or credentials"
            if camera
            else "No camera assigned to this slot"
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor if camera else Qt.CursorShape.ArrowCursor)
        self.setAccessibleName(
            (camera["name"] + " camera feed") if camera else "Unavailable camera slot"
        )
        self.update()

    def set_frame(self, pixmap: QPixmap | None) -> None:
        self.pixmap = QPixmap(pixmap) if pixmap is not None else QPixmap()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.camera_id:
            self.activated.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if self.camera_id and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        ):
            self.activated.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#080e15"))
        if not self.pixmap.isNull():
            size = self.pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(
                (self.width() - size.width()) // 2,
                (self.height() - size.height()) // 2,
                size.width(),
                size.height(),
                self.pixmap,
            )
            return
        painter.setPen(QColor("#263644"))
        cx, cy = self.width() // 2, self.height() // 2 - 36
        painter.drawRoundedRect(cx - 20, cy - 12, 40, 26, 5, 5)
        painter.drawEllipse(cx - 7, cy - 6, 14, 14)
        font = QFont(self.font())
        font.setPointSize(16)
        painter.setFont(font)
        painter.setPen(QColor("#c4cfda"))
        painter.drawText(
            self.rect().adjusted(8, 5, -8, -5), Qt.AlignmentFlag.AlignCenter, "Unavailable"
        )
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QColor("#7f94a7"))
        painter.drawText(
            self.rect().adjusted(8, 65, -8, -5), Qt.AlignmentFlag.AlignCenter, self.message
        )


class CameraTile(QFrame):
    selected = pyqtSignal(str)

    def __init__(self, slot: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.slot = slot
        self.camera: dict[str, Any] | None = None
        self.setObjectName("cameraTile")
        self.setStyleSheet(
            "QFrame#cameraTile {background:#121d28;border:1px solid #2c3d4e;border-radius:8px;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(12, 9, 12, 9)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.badge = QLabel("UNAVAILABLE")
        self.badge.setStyleSheet("font-size:10px;color:#90a3b5;")
        self.expand_button = QToolButton()
        self.expand_button.setText("↗")
        self.expand_button.setToolTip("Open camera in full view")
        self.expand_button.setAccessibleName("Open camera in full view")
        self.expand_button.clicked.connect(self.open_camera)
        top.addWidget(self.title, 1)
        top.addWidget(self.badge)
        top.addWidget(self.expand_button)
        layout.addLayout(top)
        self.canvas = CameraCanvas()
        self.canvas.activated.connect(self.open_camera)
        layout.addWidget(self.canvas, 1)
        self.hint = QLabel()
        self.hint.setStyleSheet("padding:8px 12px;color:#7f94a7;font-size:10px;")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.hint)
        self.set_camera(None)

    def set_camera(self, camera: dict[str, Any] | None) -> None:
        self.camera = camera
        self.canvas.set_camera(camera)
        self.title.setText(camera["name"] if camera else f"Slot {self.slot:02d} · Empty")
        self.title.setToolTip(camera["name"] if camera else "Add a camera to fill this slot")
        self.expand_button.setEnabled(bool(camera))
        self.expand_button.setVisible(bool(camera))
        self.hint.setText(
            "Click feed to open full view" if camera else "Add a camera to use this slot"
        )
        self.update_badge()

    def update_badge(self) -> None:
        live = self.camera is not None and not self.canvas.pixmap.isNull()
        text = "● LIVE" if live else "UNAVAILABLE"
        if live and self.camera is not None and self.camera.get("decoder", "cpu") != "cpu":
            text += " · GPU"  # same rule as the browser card: hardware decoding is active
        self.badge.setText(text)
        self.badge.setStyleSheet("font-size:10px;color:" + ("#61dfc1" if live else "#90a3b5") + ";")

    def open_camera(self) -> None:
        if self.camera:
            self.selected.emit(self.camera["id"])

    def set_frame(self, pixmap: QPixmap | None) -> None:
        self.canvas.set_frame(pixmap)
        self.update_badge()
