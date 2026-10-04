from PyQt6.QtWidgets import QMessageBox

VALUES = {
    "max_cameras": 8,
    "quota_gb": 20.0,
    "retention_days": 7,
    "session_hours": 8,
    "default_recording": False,
    "default_motion": True,
    "default_ai": False,
}
RESULT = {
    "values": VALUES,
    "deployment": {"version": "test"},
    "notes": "Saved settings apply immediately.",
}


def test_settings_load_save_cancel_and_logout(client, monkeypatch):
    window, _ = client
    window.role = "admin"
    window.token = "test"
    calls = []

    def request(path, method="GET", data=None, done=None, **kw):
        calls.append((path, method, data))
        done(RESULT)

    monkeypatch.setattr(window, "request", request)
    panel = window.settings_panel
    panel.load()
    assert panel.loaded and panel.fields["quota_gb"].value() == 20
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    panel.save()
    assert len(calls) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    panel.save()
    assert calls[-1] == ("/settings", "PUT", VALUES)
    window.clear_live_session()
    assert not panel.loaded and panel.deployment.toPlainText() == ""
    assert not window.tabs.isTabVisible(window.settings_index)


def test_viewer_cannot_load_settings(client, monkeypatch):
    window, _ = client
    window.role = "viewer"
    window.token = "test"
    monkeypatch.setattr(
        window, "request", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Unexpected call"))
    )
    window.settings_panel.load()
    assert not window.settings_panel.loaded


def test_add_camera_fetches_shared_defaults(client, monkeypatch):
    window, _ = client
    window.role = "admin"
    window.token = "test"
    got = []

    def request(path, done=None, **kw):
        assert path == "/camera-defaults"
        done({"motion": False, "recording": True, "ai": False})

    monkeypatch.setattr(window, "request", request)
    monkeypatch.setattr(window, "open_camera_form", lambda values: got.append(values))
    window.add_camera()
    assert got[0]["recording"] and not got[0]["motion"]


def test_advanced_form_contains_networks_and_restart_fields(client):
    from server import settings

    window, _ = client
    panel = window.settings_panel
    result = settings.snapshot()
    panel.populate(result)
    assert "camera_networks" in panel.fields
    assert panel.fields["camera_networks"].toPlainText()
    assert "ffmpeg_path" in panel.fields and "segment_seconds" in panel.fields
    assert len(panel.fields) == len(result["values"])
    assert panel.fields["default_motion_threshold"].decimals() == 3


def test_clear_data_cancel_and_exact_confirmation(client, monkeypatch):
    from PyQt6.QtWidgets import QInputDialog

    window, _ = client
    window.role = "admin"
    window.token = "test"
    calls = []
    monkeypatch.setattr(window, "request", lambda *args, **kw: calls.append(args))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: ("CLEAR ACTIVITY", False))
    window.clear_data("events")
    assert not calls
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: ("yes", True))
    window.clear_data("events")
    assert not calls
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: ("CLEAR ACTIVITY", True))
    window.clear_data("events")
    assert calls[0][:3] == ("/maintenance/events", "POST", {"confirmation": "CLEAR ACTIVITY"})


def test_refresh_available_for_library_and_logs(client, monkeypatch):
    window, _ = client
    window.role = "admin"
    window.token = "test"
    calls = []
    monkeypatch.setattr(window, "load_metadata", lambda: calls.append("metadata"))
    monkeypatch.setattr(window, "request", lambda path, **kw: calls.append(path))
    window.tabs.setCurrentWidget(window.recordings)
    window.refresh_current_tab()
    assert "metadata" in calls
    window.tabs.setTabVisible(window.logs_index, True)
    window.tabs.setCurrentWidget(window.logs_view)
    window.refresh_current_tab()
    assert "/logs" in calls
