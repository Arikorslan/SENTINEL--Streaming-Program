"""Administrator device provisioning; credentials are shown once, never cached."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from .main import Client


class DevicesPanel(QWidget):
    def __init__(self, client: Client) -> None:
        super().__init__()
        self.client = client
        self.rows: list[dict[str, Any]] = []
        self.token_dialog: QDialog | None = None
        self.token_field: QPlainTextEdit | None = None
        layout = QVBoxLayout(self)
        hint = QLabel(
            "Authorized devices push webcam frames over HTTPS. No webcam = status only. Install/run"
            " with the owner’s knowledge; running the agent automatically captures its first"
            " available configured webcam."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        for label, handler in [
            ("Register device", self.register_device),
            ("Refresh devices", self.load),
            ("Rotate / reactivate", self.rotate),
            ("Revoke", self.revoke),
            ("Remove device", self.remove),
        ]:
            b = QPushButton(label)
            b.clicked.connect(handler)
            bar.addWidget(b)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Device", "Connection", "Capture state", "Webcam index", "Device ID"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout.addWidget(self.table)
        self.result = QLabel(
            "Only administrators can provision devices. Tokens are device-scoped, not admin"
            " passwords."
        )
        self.result.setWordWrap(True)
        layout.addWidget(self.result)

    def clear(self) -> None:
        if self.token_dialog is not None:
            if self.token_field is not None:
                self.token_field.clear()
            self.token_dialog.reject()
        self.rows = []
        self.table.setRowCount(0)

    def load(self) -> None:
        if self.client.role != "admin" or not self.client.token:
            return

        def done(rows: list[dict[str, Any]]) -> None:
            if rows is None:
                return
            self.rows = rows
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, key in enumerate(("name", "connection", "status", "camera_index", "id")):
                    item = QTableWidgetItem(str(row[key] if row[key] is not None else "none"))
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(i, j, item)
            self.table.resizeColumnsToContents()

        self.client.request("/devices", done=done)

    def selected(self) -> dict[str, Any] | None:
        n = self.table.currentRow()
        return self.rows[n] if 0 <= n < len(self.rows) else None

    def show_token(self, result: dict[str, Any] | None) -> None:
        if result is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("One-time device credential")
        dialog.resize(680, 310)
        layout = QVBoxLayout(dialog)
        label = QLabel(
            "Save this token as device.token on the authorized device. It will not be shown again."
            " Protect the file: chmod 600 on Linux; restrictive NTFS permissions on Windows."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        field = QPlainTextEdit(result["token"])
        field.setReadOnly(True)
        layout.addWidget(field)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        self.token_dialog, self.token_field = dialog, field
        try:
            dialog.exec()
        finally:
            field.clear()
            self.token_dialog = self.token_field = None
            dialog.deleteLater()
        self.load()

    def register_device(self) -> None:
        if self.client.role != "admin":
            return
        name, ok = QInputDialog.getText(
            self,
            "Register authorized device",
            "Device name (agent auto-captures a webcam when intentionally run):",
        )
        if ok and name.strip():
            self.client.request("/devices", "POST", {"name": name.strip()}, self.show_token)

    def action(self, verb: str, message: str, method: str = "POST", token: bool = False) -> None:
        row = self.selected()
        if not row or self.client.role != "admin":
            return
        answer = QMessageBox.question(
            self,
            "Confirm device action",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        path = "/devices/" + row["id"] + ("/" + verb if verb else "")
        self.client.request(
            path,
            method,
            done=self.show_token if token else lambda r: self.load() if r else None,
        )

    def rotate(self) -> None:
        self.action(
            "rotate",
            "Replace token and reactivate this device? Update its token file and restart the"
            " agent.",
            token=True,
        )

    def revoke(self) -> None:
        self.action(
            "revoke",
            "Reject further uploads from this device? Camera enrollment/recordings are retained.",
        )

    def remove(self) -> None:
        self.action(
            "",
            "Remove device and camera enrollment? Recordings are retained.",
            method="DELETE",
        )
