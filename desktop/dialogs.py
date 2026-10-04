"""Reusable modal dialogs and small widget helpers.

Rule for every dialog here: copy plain values out *before* the dialog is deleted and never
let an asynchronous network callback refer to a dialog or its widgets.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

Yes, No = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


def ask_yes_no(parent: QWidget, title: str, text: str) -> bool:
    """Yes/No question that defaults to No."""
    return QMessageBox.question(parent, title, text, Yes | No, No) == Yes


def ok_cancel_buttons(dialog: QDialog) -> QDialogButtonBox:
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


def close_button(dialog: QDialog) -> QDialogButtonBox:
    button = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    button.rejected.connect(dialog.reject)
    return button


FORM_DIALOG_MIN_WIDTH = 520  # logical pixels; form fields were too narrow for URLs


def run_dialog(dialog: QDialog) -> bool:
    """Show a dialog modally, always delete it afterwards, and report acceptance."""
    try:
        return dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()


def fill_table(table: QTableWidget, rows: list[list[str]]) -> None:
    """Fill a table with read-only text cells."""
    table.setRowCount(len(rows))
    for row_index, values in enumerate(rows):
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row_index, column, item)
    table.resizeColumnsToContents()


def ask_login(parent: QWidget, default_base: str) -> tuple[str, dict[str, str]] | None:
    """Return (backend URL, credentials), or None if cancelled. The password field is wiped."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Sign in to Sentinel")
    dialog.setMinimumWidth(FORM_DIALOG_MIN_WIDTH)  # keep long backend URLs readable
    form = QFormLayout(dialog)
    server = QLineEdit(default_base)
    username, password = QLineEdit(), QLineEdit()
    password.setEchoMode(QLineEdit.EchoMode.Password)
    form.addRow("Backend URL (HTTPS for remote access)", server)
    form.addRow("Username", username)
    form.addRow("Password", password)
    form.addRow(ok_cancel_buttons(dialog))
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        base = server.text().strip().rstrip("/")
        credentials = {"username": username.text(), "password": password.text()}
        password.clear()
        return base, credentials
    finally:
        dialog.deleteLater()


# ---- Add camera --------------------------------------------------------------------------------

CAMERA_TEXT_FIELDS = [
    ("name", "Name"),
    ("rtsp_url", "RTSP URL (optional full link)"),
    ("host", "Camera IP (if no URL)"),
    ("path", "RTSP path"),
    ("username", "Camera username"),
    ("password", "Camera password"),
]
SECRET_CAMERA_FIELDS = ("password", "rtsp_url")
CAMERA_PORT_FIELDS = [  # key, label, default, minimum, maximum
    ("port", "RTSP port", 554, 1, 65535),
    ("onvif_port", "ONVIF port", 80, 1, 65535),
    ("usb_index", "Server USB index", 0, 0, 15),
    ("fps", "Processing / recording FPS", 12, 1, 30),
]
CAMERA_FEATURES = ["recording", "motion", "ai"]
DEFAULT_RTSP_PATH = "/Streaming/Channels/102"
CAMERA_FORM_HINT = (
    "Paste a full rtsp:// link or fill IP/port/path. Embedded URL credentials override separate "
    "credentials.\nNew hostnames and public IPs will ask for your approval. USB webcams must be "
    "on the backend host."
)


def ask_camera(parent: QWidget, defaults: dict) -> dict | None:
    """Collect a new camera's settings. Secret fields are wiped before the dialog closes."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Add IP camera or server webcam")
    dialog.setMinimumWidth(FORM_DIALOG_MIN_WIDTH)  # RTSP URLs and paths stay readable
    form = QFormLayout(dialog)

    texts: dict[str, QLineEdit] = {}
    for key, label in CAMERA_TEXT_FIELDS:
        entry = QLineEdit()
        entry.setObjectName("camera_" + key)
        if key in SECRET_CAMERA_FIELDS:
            entry.setEchoMode(QLineEdit.EchoMode.Password)
        if key == "path":
            entry.setText(defaults.get("path", DEFAULT_RTSP_PATH))
        texts[key] = entry
        form.addRow(label, entry)

    show_url = QCheckBox("Show RTSP URL")
    show_url.toggled.connect(
        lambda checked: texts["rtsp_url"].setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
    )
    form.addRow(show_url)

    kind = QComboBox()
    kind.addItems(["ip", "usb"])
    form.addRow("Type", kind)

    numbers: dict[str, Any] = {}
    for key, label, default, minimum, maximum in CAMERA_PORT_FIELDS:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setValue(defaults.get(key, default))
        numbers[key] = spin
        form.addRow(label, spin)
    threshold = QDoubleSpinBox()
    threshold.setDecimals(3)
    threshold.setRange(0.001, 1)
    threshold.setSingleStep(0.005)
    threshold.setValue(defaults.get("motion_threshold", 0.025))
    numbers["motion_threshold"] = threshold
    form.addRow("Motion threshold (fraction)", threshold)

    checks: dict[str, QCheckBox] = {}
    for key in CAMERA_FEATURES:
        box = QCheckBox()
        box.setChecked(defaults.get(key, key == "motion"))
        checks[key] = box
        form.addRow(key.title(), box)

    hint = QLabel(CAMERA_FORM_HINT)
    hint.setWordWrap(True)
    form.addRow(hint)
    form.addRow(ok_cancel_buttons(dialog))
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        data: dict = {key: entry.text() for key, entry in texts.items()}
        data.update({key: spin.value() for key, spin in numbers.items()})
        data.update({key: box.isChecked() for key, box in checks.items()})
        data["kind"] = kind.currentText()
        for key in SECRET_CAMERA_FIELDS:
            texts[key].clear()
        return data
    finally:
        dialog.deleteLater()


def ask_host(parent: QWidget) -> tuple[str, int] | None:
    """Ask for an exact host/IP and RTSP port to pre-approve."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Approve exact camera destination")
    form = QFormLayout(dialog)
    host = QLineEdit()
    port = QSpinBox()
    port.setRange(1, 65535)
    port.setValue(554)
    form.addRow("Hostname / IP only (not a URL)", host)
    form.addRow("RTSP port", port)
    form.addRow(ok_cancel_buttons(dialog))
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return host.text().strip(), port.value()
    finally:
        dialog.deleteLater()


def choose_allowed_host(parent: QWidget, result: dict) -> dict | None:
    """Show saved host approvals; return a copy of the one picked for removal, if any."""
    saved = result["saved"]
    dialog = QDialog(parent)
    dialog.setWindowTitle("Allowed camera hosts and IPs")
    dialog.resize(780, 440)
    layout = QVBoxLayout(dialog)
    hint = QLabel(
        "Saved approvals are exact host/IP + RTSP port pairs. Forgetting an approval affects "
        "future enrollment only; existing cameras keep running. Environment/network rules remain "
        "in effect."
    )
    hint.setWordWrap(True)
    layout.addWidget(hint)

    table = QTableWidget(0, 3)
    table.setHorizontalHeaderLabels(["Host / IP", "RTSP port", "Approved by"])
    fill_table(table, [[r["target"], str(r["port"]), r["approved_by"]] for r in saved])
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    layout.addWidget(table)

    configured = QLabel(
        "Configured hosts: "
        + (", ".join(result["configured_hosts"]) or "None")
        + "\nConfigured networks: "
        + ", ".join(result["configured_networks"])
    )
    configured.setTextFormat(Qt.TextFormat.PlainText)
    configured.setWordWrap(True)
    layout.addWidget(configured)

    picked: list[dict] = []

    def pick() -> None:
        row = table.currentRow()
        if row >= 0:
            picked.append(dict(saved[row]))
            dialog.accept()

    forget = QPushButton("Forget selected approval")
    forget.clicked.connect(pick)
    layout.addWidget(forget)
    layout.addWidget(close_button(dialog))
    run_dialog(dialog)
    return picked[0] if picked else None


def show_text(
    parent: QWidget,
    title: str,
    text: str,
    actions: Sequence[tuple[str, Callable[[], object]]] = (),
) -> None:
    """Read-only text dialog with optional (label, callback) buttons underneath."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.resize(850, 650)
    layout = QVBoxLayout(dialog)
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setPlainText(text)
    layout.addWidget(view)
    for label, callback in actions:
        button = QPushButton(label)
        button.clicked.connect(lambda _checked=False, run=callback: run())
        layout.addWidget(button)
    layout.addWidget(close_button(dialog))
    run_dialog(dialog)
