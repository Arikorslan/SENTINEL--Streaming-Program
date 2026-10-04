"""Recording library, activity table and local playback widgets."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QTableWidget, QVBoxLayout, QWidget

from .dialogs import fill_table

RECORDING_ID_COLUMN = 3


def local_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def recordings_table() -> QTableWidget:
    table = QTableWidget(0, 4)
    table.setHorizontalHeaderLabels(
        ["Camera", "Created (local)", "Size", "Recording ID · double-click to play"]
    )
    return table


def events_table() -> QTableWidget:
    table = QTableWidget(0, 4)
    table.setHorizontalHeaderLabels(["Camera", "Type", "Details", "Created (local)"])
    return table


def show_recordings(table: QTableWidget, rows: list[dict], names: dict[str, str]) -> None:
    fill_table(
        table,
        [
            [
                names.get(r["camera_id"], r["camera_id"]),
                local_time(r["created"]),
                f"{r['size'] / 1e6:.1f} MB",
                r["id"],
            ]
            for r in rows
        ],
    )


def show_events(table: QTableWidget, rows: list[dict], names: dict[str, str]) -> None:
    fill_table(
        table,
        [
            [
                names.get(r["camera_id"], r["camera_id"]),
                r["kind"],
                r["details"],
                local_time(r["created"]),
            ]
            for r in rows
        ],
    )


class PlaybackPanel(QWidget):
    """Plays a downloaded recording from a private temporary folder removed on exit."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.temp = tempfile.TemporaryDirectory(prefix="sentinel-playback-")
        layout = QVBoxLayout(self)
        self.video = QVideoWidget()
        layout.addWidget(self.video)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        controls = QHBoxLayout()
        for label, slot in [
            ("Play", self.player.play),
            ("Pause", self.player.pause),
            ("Stop", self.player.stop),
        ]:
            button = QPushButton(label)
            button.clicked.connect(slot)
            controls.addWidget(button)
        layout.addLayout(controls)

    def stop(self) -> None:
        self.player.stop()
        self.player.setSource(QUrl())

    def play_bytes(self, recording_id: str, raw: bytes) -> None:
        self.stop()
        path = Path(self.temp.name) / (recording_id + ".mp4")
        path.write_bytes(raw)
        path.chmod(0o600)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def cleanup(self) -> None:
        self.stop()
        self.temp.cleanup()
