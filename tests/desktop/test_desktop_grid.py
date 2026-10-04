"""Real-widget regression checks for a four-slot wall and full-view navigation."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time

import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
pytest.importorskip("PyQt6.QtMultimedia", exc_type=ImportError)
from PyQt6.QtCore import QBuffer, QByteArray, QCoreApplication, QEvent, QIODevice, Qt
from PyQt6.QtGui import QColor, QPixmap
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication

from desktop.live_view import CameraCanvas, LiveView
from desktop.main import Client


def cameras(count):
    return [
        {
            "id": str(i),
            "name": f"Camera {i+1}",
            "kind": "ip",
            "status": "online",
            "recording": False,
            "motion": True,
            "ai": False,
            "recording_status": "off",
            "ai_status": "unavailable",
        }
        for i in range(count)
    ]


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def wall(app):
    widget = LiveView()
    widget.resize(1100, 760)
    widget.show()
    widget.activateWindow()
    app.processEvents()
    yield widget
    widget.close()
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_empty_grid_has_four_unavailable_slots(wall):
    assert len(wall.tiles) == 4 and wall.grid.count() == 4
    assert wall.visible_camera_ids() == []
    assert all(tile.camera is None and tile.badge.text() == "UNAVAILABLE" for tile in wall.tiles)
    assert all(not tile.expand_button.isEnabled() for tile in wall.tiles)
    assert not wall.previous_button.isEnabled() and not wall.next_button.isEnabled()
    QTest.mouseClick(wall.tiles[0].canvas, Qt.MouseButton.LeftButton)
    assert wall.selected_id is None


@pytest.mark.parametrize("count", [1, 4, 5, 8, 9])
def test_four_slots_per_page_and_empty_tail(wall, count):
    wall.set_cameras(cameras(count), "admin")
    assert len(wall.tiles) == 4
    assert wall.page_count == max(1, (count + 3) // 4)
    for index in range(wall.page_count):
        assert wall.page_index == index
        expected = [str(i) for i in range(index * 4, min(count, index * 4 + 4))]
        assert wall.visible_camera_ids() == expected
        assert [tile.canvas.camera_id for tile in wall.tiles] == expected + [None] * (
            4 - len(expected)
        )
        wall.change_page(1)
    assert not wall.next_button.isEnabled()


def test_click_full_view_and_back_preserves_page(wall, app):
    wall.set_cameras(cameras(6), "admin")
    wall.change_page(1)
    app.processEvents()
    QTest.mouseClick(wall.tiles[1].canvas, Qt.MouseButton.LeftButton)
    assert wall.selected_id == "5"
    assert wall.stack.currentWidget() is wall.detail_page
    assert wall.visible_camera_ids() == ["5"]
    QTest.mouseClick(wall.back_button, Qt.MouseButton.LeftButton)
    assert wall.stack.currentWidget() is wall.grid_page
    assert wall.page_index == 1 and wall.visible_camera_ids() == ["4", "5"]


def test_escape_returns_to_grid(wall, app):
    wall.set_cameras(cameras(2), "admin")
    wall.open_camera("0")
    wall.activateWindow()
    wall.back_button.setFocus()
    app.processEvents()
    QTest.keyClick(wall.back_button, Qt.Key.Key_Escape)
    app.processEvents()
    assert wall.selected_id is None
    assert wall.stack.currentWidget() is wall.grid_page


def test_live_frame_in_both_views_and_error_placeholder(wall):
    wall.set_cameras(cameras(1), "admin")
    pix = QPixmap(640, 360)
    pix.fill(QColor("#ff0000"))
    wall.update_frame("0", pix)
    assert wall.tiles[0].badge.text() == "● LIVE"
    wall.open_camera("0")
    assert not wall.detail_canvas.pixmap.isNull()
    wall.update_frame("0", None)
    assert wall.detail_canvas.pixmap.isNull()
    assert wall.tiles[0].badge.text() == "UNAVAILABLE"
    assert "0" not in wall.frames


def test_badge_marks_gpu_decoded_cameras(wall):
    feeds = cameras(2)
    feeds[0]["decoder"] = "d3d11"
    feeds[1]["decoder"] = "cpu"
    wall.set_cameras(feeds, "admin")
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.green)
    wall.update_frame("0", pix)
    wall.update_frame("1", pix)
    assert wall.tiles[0].badge.text() == "● LIVE · GPU"
    assert wall.tiles[1].badge.text() == "● LIVE"


def test_expired_frames_do_not_look_live(wall):
    wall.set_cameras(cameras(1), "admin")
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.blue)
    wall.update_frame("0", pix)
    wall.open_camera("0")
    wall.frames["0"] = (pix, time.monotonic() - 11)
    wall.expire_frames()
    assert wall.tiles[0].canvas.pixmap.isNull() and wall.detail_canvas.pixmap.isNull()


def test_deleting_selected_camera_returns_to_valid_grid(wall):
    wall.set_cameras(cameras(5), "admin")
    wall.change_page(1)
    wall.open_camera("4")
    wall.set_cameras(cameras(2), "admin")
    assert wall.selected_id is None and wall.page_index == 0
    assert wall.visible_camera_ids() == ["0", "1"]


def test_hidden_page_frames_never_overwrite_other_tiles(wall):
    wall.set_cameras(cameras(8), "admin")
    wall.change_page(1)
    pix = QPixmap(16, 16)
    pix.fill(Qt.GlobalColor.red)
    wall.update_frame("0", pix)
    assert all(tile.canvas.pixmap.isNull() for tile in wall.tiles)


def test_viewer_cannot_emit_control_requests(wall):
    wall.set_cameras(cameras(1), "viewer")
    wall.open_camera("0")
    feature = QSignalSpy(wall.feature_requested)
    ptz = QSignalSpy(wall.ptz_requested)
    wall.toggle_feature("recording")
    wall.move_camera({"x": 0.4})
    assert len(feature) == 0 and len(ptz) == 0
    assert wall.controls.isHidden()
    wall.set_cameras(cameras(1), "operator")
    wall.toggle_feature("recording")
    wall.move_camera({"x": 0.4})
    assert list(feature[0]) == ["0", "recording", True]
    assert list(ptz[0]) == ["0", {"x": 0.4}]


def test_canvas_letterboxes_instead_of_stretching(app):
    canvas = CameraCanvas()
    canvas.resize(400, 400)
    pix = QPixmap(640, 360)
    pix.fill(QColor("#ff0000"))
    canvas.set_frame(pix)
    image = canvas.grab().toImage()
    assert image.pixelColor(200, 200).name() == "#ff0000"
    assert image.pixelColor(200, 5).name() == "#080e15"
    canvas.deleteLater()


def test_reset_clears_frames_and_returns_to_empty_grid(wall):
    wall.set_cameras(cameras(5), "admin")
    wall.change_page(1)
    wall.open_camera("4")
    pix = QPixmap(16, 16)
    pix.fill(Qt.GlobalColor.blue)
    wall.update_frame("4", pix)
    wall.reset()
    assert wall.page_index == 0 and wall.selected_id is None and not wall.frames
    assert all(tile.camera is None and tile.canvas.pixmap.isNull() for tile in wall.tiles)


def test_client_polls_four_or_one_and_ignores_late_hidden_response(app, monkeypatch):
    from PyQt6.QtCore import QTimer

    monkeypatch.setattr(QTimer, "singleShot", lambda *a: None)
    client = Client()
    client.timer.stop()
    client.metadata_timer.stop()
    client.token = "test"
    client.role = "admin"
    requests = []

    def request(path, **kwargs):
        requests.append((path, kwargs["done"]))

    monkeypatch.setattr(client, "request", request)
    # Older backend without the stream endpoint: every visible camera falls back to snapshots.
    monkeypatch.setattr(client.streams, "sync", lambda base, token, wanted: list(wanted))
    client.live_view.set_cameras(cameras(8), "admin")
    assert len(requests) == 4
    assert {path for path, _ in requests} == {"/cameras/" + str(i) + "/snapshot" for i in range(4)}
    old_callback = requests[0][1]
    client.pending.clear()
    requests.clear()
    client.live_view.change_page(1)
    assert len(requests) == 4
    pix = QPixmap(16, 16)
    pix.fill(Qt.GlobalColor.red)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pix.save(buffer, "PNG")
    old_callback(bytes(data))
    assert all(tile.canvas.pixmap.isNull() for tile in client.live_view.tiles)
    client.pending.clear()
    requests.clear()
    client.live_view.open_camera("4")
    assert [path for path, _ in requests] == ["/cameras/4/snapshot"]
    requests[0][1](bytes(data))
    assert not client.live_view.detail_canvas.pixmap.isNull()
    client.clear_live_session()
    assert client.live_view.visible_camera_ids() == [] and not client.live_view.frames
    client.temp.cleanup()
    client.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
