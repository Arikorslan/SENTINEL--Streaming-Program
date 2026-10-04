"""Administrator maintenance: clear stored data, recording diagnostics and self-test."""

from __future__ import annotations

import json
from functools import partial
from typing import TYPE_CHECKING, Any

from PyQt6.QtWidgets import QInputDialog, QMessageBox

from .dialogs import ask_yes_no, show_text

if TYPE_CHECKING:
    from .main import Client

# Typing the exact phrase is required. Security audit history is never cleared.
CLEAR_PHRASES = {
    "logs": "CLEAR LOGS",
    "events": "CLEAR ACTIVITY",
    "recordings": "DELETE RECORDINGS",
}


class Maintenance:
    def __init__(self, client: Client) -> None:
        self.client = client

    def clear_data(self, kind: str) -> None:
        client = self.client
        if not client.require_admin():
            return
        phrase = CLEAR_PHRASES[kind]
        text, ok = QInputDialog.getText(
            client,
            "Confirm irreversible action",
            f"This permanently clears {kind}. Audit history stays intact. Running cameras "
            f"continue; new data may appear.\nType {phrase} to confirm:",
        )
        if not ok or text != phrase:
            return

        def done(result: Any) -> None:
            if not result:
                return
            message = (
                f"{result['message']} Deleted: {result['deleted']}; failed: {result['failed']}"
            )
            QMessageBox.information(client, "Maintenance result", message)
            client.load_metadata()
            if kind == "logs":
                client.load_logs()

        client.request("/maintenance/" + kind, "POST", {"confirmation": phrase}, done)

    def show_recording_diagnostics(self) -> None:
        client = self.client
        if not client.require_admin():
            return

        def done(result: Any) -> None:
            if not result:
                return
            text = json.dumps(result, indent=2, ensure_ascii=False)
            client.settings_panel.diagnostics.setPlainText(text)
            actions = [("Run synthetic recording self-test", self.test_recording)]
            for camera in result["cameras"]:
                if camera["enabled"]:
                    actions.append(
                        (
                            "Finish segment now: " + camera["name"],
                            partial(self.finalize_camera, camera["id"]),
                        )
                    )
            show_text(client, "Recording diagnostics", text, actions)

        client.request("/recording-diagnostics", done=done)

    def test_recording(self) -> None:
        client = self.client
        if client.role != "admin" or not client.token:
            return
        client.request(
            "/recording-self-test",
            "POST",
            done=lambda result: (
                QMessageBox.information(client, "Recording self-test", result["message"])
                if result
                else None
            ),
        )

    def show_performance(self) -> None:
        """Show decoder/encoder/AI hardware status and per-camera frame rates."""
        client = self.client
        if not client.require_admin():
            return

        def done(result: Any) -> None:
            if not result:
                return
            text = performance_text(result)
            client.settings_panel.diagnostics.setPlainText(text)
            show_text(client, "Performance / GPU status", text, [])

        client.request("/performance", done=done)

    def finalize_camera(self, camera_id: str) -> None:
        client = self.client
        question = (
            "Close this camera's current recording segment now and encode it in the background?"
            " Live view is not interrupted."
        )
        if not ask_yes_no(client, "Finish segment now?", question):
            return
        client.request(
            "/cameras/" + camera_id + "/finalize",
            "POST",
            done=lambda result: (
                QMessageBox.information(client, "Finalize request", result["message"])
                if result
                else None
            ),
        )


def performance_text(report: dict[str, Any]) -> str:
    """Readable summary of ``/api/performance``."""
    encoder, ai, live, system = report["encoder"], report["ai"], report["live"], report["system"]
    tested = ", ".join(
        f"{item['encoder']}: {'yes' if item['available'] else 'no'}" for item in encoder["probed"]
    )
    lines = [
        f"System: {system['platform']} · {system['cpu_count']} CPU threads · OpenCV"
        f" {system['opencv_version']}",
        f"Video decoding: setting {report['decode']['setting']} · GPU-decoded cameras:"
        f" {report['decode']['gpu_cameras']}",
        f"Recording encoder: {encoder['active']} ({'GPU' if encoder['hardware'] else 'CPU'})"
        f" · setting {encoder['requested']} · tested: {tested or 'none'}",
        f"AI detection: {ai['device']} · half precision: {'yes' if ai['half_precision'] else 'no'}"
        f" · image size {ai['image_size']}",
        f"Live streaming: {live['active_streams']}/{live['max_streams']} streams · up to"
        f" {live['max_fps']} fps · {live['preview']} · JPEG {live['jpeg_quality']}",
        "",
    ]
    for camera in report["cameras"]:
        lines.append(
            f"{camera['name']}: {camera['status']} · decoder {camera['decoder']} · camera"
            f" {camera['source_fps']} fps · live {camera['live_fps']} fps · recording"
            f" {camera['processing_fps']} fps"
        )
    return "\n".join(lines)
