"""Optional real-Qt regression tests for destroyed login widgets.
Run with QT_QPA_PLATFORM=offscreen on a headless host with the desktop extra.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QDialog, QLineEdit, QMessageBox


@pytest.mark.parametrize("success", [True, False])
def test_login_callback_after_dialog_destruction(client, monkeypatch, success):
    window, scheduled = client
    dialogs, widgets, callbacks, requests, loaded = [], [], [], [], []

    def accept(dialog):
        fields = dialog.findChildren(QLineEdit)
        assert len(fields) == 3
        fields[0].setText("http://127.0.0.1:8000")
        fields[1].setText("tester")
        fields[2].setText("unit-test-password")
        dialogs.append(dialog)
        widgets.extend(fields)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", accept)

    def delayed_request(path, method, data, done):
        assert widgets[-1].text() == ""  # Cleared synchronously, before the response.
        requests.append((path, method, dict(data)))
        callbacks.append(done)

    monkeypatch.setattr(window, "request", delayed_request)
    monkeypatch.setattr(window, "load_cameras", lambda: loaded.append("cameras"))
    monkeypatch.setattr(window, "load_metadata", lambda: loaded.append("metadata"))
    window.login()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(dialogs[0])
    assert all(sip.isdeleted(field) for field in widgets)
    assert requests == [
        ("/login", "POST", {"username": "tester", "password": "unit-test-password"})
    ]
    # The original code raises RuntimeError here, after the QLineEdit has died.
    callbacks[0](
        {"token": "test-session", "role": "admin", "username": "tester"} if success else None
    )
    if success:
        assert window.token == "test-session"
        assert loaded == ["cameras", "metadata"]
    else:
        assert not loaded
        assert len(scheduled) == 2  # Initial login and one safe retry.


def test_cancel_login_disposes_dialog_without_request(client, monkeypatch):
    window, _ = client
    dialogs = []

    def cancel(dialog):
        dialogs.append(dialog)
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", cancel)
    monkeypatch.setattr(
        window, "request", lambda *a, **k: pytest.fail("Cancellation must not send credentials")
    )
    window.login()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(dialogs[0])


def test_desktop_camera_form_accepts_masked_rtsp_url(client, monkeypatch):
    window, _ = client
    window.role = "admin"
    window.token = "test-token"
    submitted = []

    def accept(dialog):
        fields = [
            field
            for field in dialog.findChildren(QLineEdit)
            if field.objectName().startswith("camera_")
        ]
        assert len(fields) == 6
        fields[0].setText("Front camera")
        assert fields[1].echoMode() == QLineEdit.EchoMode.Password
        fields[1].setText("rtsp://viewer:secret@192.168.1.64/live")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", accept)
    monkeypatch.setattr(
        window,
        "request",
        lambda path, method, data, done: submitted.append((path, method, dict(data))),
    )
    window.open_camera_form({"recording": False, "motion": True, "ai": False})
    assert submitted[0][0] == "/camera-targets/check"
    assert submitted[0][2]["rtsp_url"] == "rtsp://viewer:secret@192.168.1.64/live"


@pytest.mark.parametrize("accept", [False, True])
def test_destination_confirmation(client, monkeypatch, accept):
    window, _ = client
    window.role = "admin"
    window.token = "test-token"
    calls = []
    prompts = []

    def request(path, method="GET", data=None, done=None, **kw):
        calls.append((path, dict(data or {})))
        if path.endswith("/check"):
            done({"approval_required": True, "target": "camera.example", "port": 8554})
        elif path.endswith("/approve"):
            done({"approved": True})
        elif path == "/cameras":
            done({"id": "camera"})

    def question(*args):
        prompts.append(args[2])
        assert args[-1] == QMessageBox.StandardButton.No
        return QMessageBox.StandardButton.Yes if accept else QMessageBox.StandardButton.No

    monkeypatch.setattr(window, "request", request)
    monkeypatch.setattr(window, "load_cameras", lambda: None)
    monkeypatch.setattr(QMessageBox, "question", question)
    window.enroll_camera(
        {"name": "Cloud", "rtsp_url": "rtsp://camera.example:8554/live?token=secret-value"}
    )
    assert len(calls) == (3 if accept else 1)
    assert "secret-value" not in prompts[0]
    if accept:
        assert calls[1] == (
            "/camera-targets/approve",
            {"target": "camera.example", "port": 8554, "confirmed": True},
        )
        assert calls[2][1]["rtsp_url"].endswith("secret-value")


def test_lan_enrollment_no_prompt(client, monkeypatch):
    window, _ = client
    window.role = "admin"
    window.token = "test-token"
    calls = []

    def request(path, method="GET", data=None, done=None, **kw):
        calls.append(path)
        done({"approval_required": False} if path.endswith("/check") else {"id": "ok"})

    monkeypatch.setattr(window, "request", request)
    monkeypatch.setattr(window, "load_cameras", lambda: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: pytest.fail("Unexpected prompt"))
    window.enroll_camera({"name": "LAN", "host": "192.168.1.2"})
    assert calls == ["/camera-targets/check", "/cameras"]


def test_tab_labels_show_literal_ampersands(client):
    """A single "&" in a Qt label is a mnemonic marker and disappears ("Activity _alerts")."""
    window, _scheduled = client
    labels = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    for label in labels:
        assert "&" not in label.replace("&&", ""), label
    assert "Activity && alerts" in labels


def test_form_dialogs_are_wide_enough_for_urls():
    from desktop.dialogs import FORM_DIALOG_MIN_WIDTH

    assert FORM_DIALOG_MIN_WIDTH >= 480
