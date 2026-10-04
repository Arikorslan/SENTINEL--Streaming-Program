"""Capture PyQt6 desktop-dashboard screenshots for the user manual (offscreen, real backend).

Usage:
    QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 MANUAL_URL=http://127.0.0.1:8000 \\
        MANUAL_PASSWORD=... python docs/manual/tools/capture_desktop.py
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEventLoop, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QWidget  # noqa: E402

from desktop.dialogs import ask_login  # noqa: E402
from desktop.main import STYLESHEET, Client  # noqa: E402

URL = os.getenv("MANUAL_URL", "http://127.0.0.1:8000")
PASSWORD = os.environ["MANUAL_PASSWORD"]
OUT = Path(__file__).resolve().parent.parent / "images"
OUT.mkdir(parents=True, exist_ok=True)


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def save(widget: QWidget, name: str) -> None:
    widget.grab().save(str(OUT / f"{name}.png"))
    print("saved", name)


def grab_modal(
    name: str, trigger: Callable[[], object], prepare: Callable[[QDialog], None] | None = None
) -> None:
    """Run `trigger`, wait for the modal dialog it opens, screenshot it, then dismiss it."""
    state = {"done": False, "ticks": 0}
    poll = QTimer()

    def check() -> None:
        state["ticks"] += 1
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QDialog) and not state["done"]:
            poll.stop()
            if prepare:
                prepare(dialog)

            def finish() -> None:
                save(dialog, name)
                state["done"] = True
                dialog.reject()

            QTimer.singleShot(900, finish)
        elif state["ticks"] > 100:
            poll.stop()
            state["done"] = True
            print("no dialog for", name)

    poll.timeout.connect(check)
    poll.start(100)
    trigger()
    while not state["done"]:
        wait(100)
    wait(300)


class ManualClient(Client):
    def login(self) -> None:
        """Sign in with the manual account instead of the interactive dialog."""
        self.base = URL
        self.request("/login", "POST", {"username": "admin", "password": PASSWORD}, self.signed_in)


def fill_login(dialog: QDialog) -> None:
    fields = dialog.findChildren(QLineEdit)
    fields[0].setText("https://cctv.example.home")
    fields[1].setText("admin")
    fields[2].setText("password-hidden")


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")  # identical to desktop.main.main()
    app.setStyleSheet(STYLESHEET)
    holder = QWidget()
    holder.resize(900, 600)
    grab_modal("desktop-01-login", lambda: ask_login(holder, URL), fill_login)

    window = ManualClient()
    window.resize(1440, 900)
    window.show()
    wait(12000)  # sign-in, camera list, MJPEG streams
    save(window, "desktop-02-live")

    tabs = window.tabs
    titles = {tabs.tabText(i).replace("&&", "&"): i for i in range(tabs.count())}
    for title, name, delay in [
        ("Recordings", "desktop-03-recordings", 2500),
        ("Activity & alerts", "desktop-04-events", 2500),
    ]:
        tabs.setCurrentIndex(titles[title])
        window.refresh_current_tab()
        wait(delay)
        save(window, name)

    # Playback is not captured: Qt's video widget cannot be grabbed on the offscreen platform.

    for title, name in [
        ("Settings", "desktop-06-settings"),
        ("System logs", "desktop-07-logs"),
        ("Devices", "desktop-08-devices"),
    ]:
        tabs.setCurrentIndex(titles[title])
        window.refresh_current_tab()
        wait(2500)
        save(window, name)

    tabs.setCurrentIndex(titles["Live overview"])
    wait(3000)
    grab_modal("desktop-09-add-camera", window.add_camera)
    grab_modal("desktop-10-recording-diagnostics", window.show_recording_diagnostics)
    grab_modal("desktop-11-performance", window.maintenance.show_performance)

    window.timer.stop()
    window.metadata_timer.stop()
    window.streams.stop_all() if hasattr(window.streams, "stop_all") else None
    window.temp.cleanup()
    app.quit()


if __name__ == "__main__":
    main()
