"""Fixtures for real-Qt desktop tests (run headless with QT_QPA_PLATFORM=offscreen).

Tests are skipped when PyQt6 or its multimedia libraries are unavailable.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)

from PyQt6.QtCore import QCoreApplication, QEvent, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import desktop.main as desktop  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def client(qt_app, monkeypatch):
    scheduled = []
    monkeypatch.setattr(QTimer, "singleShot", lambda ms, fn: scheduled.append(fn))
    window = desktop.Client()
    window.timer.stop()
    window.metadata_timer.stop()
    yield window, scheduled
    window.player.stop()
    window.temp.cleanup()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
