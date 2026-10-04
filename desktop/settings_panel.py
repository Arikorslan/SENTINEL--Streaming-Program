"""Admin Settings tab: shared backend preferences.

Fields the backend adds later appear automatically from its schema, grouped by section.
No credentials are edited here and all networking is asynchronous.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .dialogs import ask_yes_no

if TYPE_CHECKING:
    from .main import Client

Field = QCheckBox | QComboBox | QSpinBox | QDoubleSpinBox | QPlainTextEdit | QLineEdit

NUMBER_SETTINGS = [  # key, label, minimum, maximum
    ("max_cameras", "Camera limit", 1, 64),
    ("quota_gb", "Recording quota (GB)", 1, 100000),
    ("retention_days", "Recording retention (days)", 1, 3650),
    ("session_hours", "New session lifetime (hours)", 1, 168),
]
DEFAULT_FEATURE_SETTINGS = [
    ("default_recording", "Record new cameras by default"),
    ("default_motion", "Motion alerts for new cameras"),
    ("default_ai", "AI detection for new cameras (local model required)"),
]
CLEAR_ACTIONS = [
    ("logs", "Clear application logs"),
    ("events", "Clear activity / alerts"),
    ("recordings", "Delete finalized recordings"),
]
SAVE_WARNING = (
    "Apply these settings for all users? Lowering quota or retention may permanently delete old "
    "recordings on the next cleanup. Network/host changes affect future enrollments. RESTART "
    "fields can change connectivity or load trusted local executables/models after restart. "
    "Existing sessions and camera feature choices are unchanged."
)


def field_for(spec: dict) -> Field:
    """Create an editor widget for one schema entry."""
    kind = spec.get("type")
    if kind == "boolean":
        return QCheckBox()
    if spec.get("enum"):
        choice = QComboBox()
        choice.addItems([str(option) for option in spec["enum"]])
        return choice
    low, high = spec.get("minimum", 0), spec.get("maximum", 1_000_000)
    if kind == "number":
        decimal = QDoubleSpinBox()
        decimal.setDecimals(3)
        decimal.setRange(low, high)
        return decimal
    if kind == "integer":
        whole = QSpinBox()
        whole.setRange(int(low), int(high))
        return whole
    if kind == "array":
        lines = QPlainTextEdit()
        lines.setMaximumHeight(90)
        return lines
    return QLineEdit()


def set_value(field: Field, value: Any) -> None:
    if isinstance(field, QCheckBox):
        field.setChecked(value)
    elif isinstance(field, QComboBox):
        field.setCurrentText(str(value))
    elif isinstance(field, QPlainTextEdit):
        field.setPlainText("\n".join(value))
    elif isinstance(field, QLineEdit):
        field.setText(value)
    elif isinstance(field, QDoubleSpinBox):
        field.setValue(float(value))
    else:
        field.setValue(int(value))


def get_value(field: Field) -> Any:
    if isinstance(field, QCheckBox):
        return field.isChecked()
    if isinstance(field, QComboBox):
        return field.currentText()
    if isinstance(field, QPlainTextEdit):
        return [line.strip() for line in field.toPlainText().splitlines() if line.strip()]
    if isinstance(field, QLineEdit):
        return field.text()
    return field.value()


def reset_value(field: Field) -> None:
    if isinstance(field, QCheckBox):
        field.setChecked(False)
    elif isinstance(field, QComboBox):
        field.setCurrentIndex(0)
    elif isinstance(field, (QLineEdit, QPlainTextEdit)):
        field.clear()
    elif isinstance(field, QDoubleSpinBox):
        field.setValue(field.minimum())
    else:
        field.setValue(field.minimum())


def pending_text(result: dict) -> str:
    return "Pending restart: " + (", ".join(result.get("restart_pending", [])) or "None")


class SettingsPanel(QWidget):
    def __init__(self, client: Client) -> None:
        super().__init__()
        self.client = client
        self.fields: dict[str, Field] = {}
        self.extra_forms: dict[str, QFormLayout] = {}
        self.loaded = False

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.addWidget(QLabel("Settings · shared by all dashboards"))
        self.message = QLabel("Administrator access required.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        form = QFormLayout()
        layout.addLayout(form)
        for key, label, low, high in NUMBER_SETTINGS:
            field = QDoubleSpinBox() if key == "quota_gb" else QSpinBox()
            field.setRange(low, high)
            self.fields[key] = field
            form.addRow(label, field)
        for key, label in DEFAULT_FEATURE_SETTINGS:
            self.fields[key] = QCheckBox()
            form.addRow(label, self.fields[key])
        self.extra_layout = QVBoxLayout()
        layout.addLayout(self.extra_layout)

        self.save_button = self._button(layout, "Save settings", self.save)
        self.save_button.setEnabled(False)
        self._button(layout, "Reload saved settings / discard edits", self.load)
        self._button(layout, "Manage allowed hosts / IPs", client.show_allowed_hosts)
        self._button(layout, "Approve a host / IP", client.approve_host)
        for kind, label in CLEAR_ACTIONS:
            self._button(layout, label, lambda _checked=False, k=kind: client.clear_data(k))
        self._button(layout, "Recording diagnostics / refresh", client.show_recording_diagnostics)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setMinimumHeight(140)
        layout.addWidget(self.diagnostics)
        self._button(layout, "Run synthetic recording self-test", client.test_recording)
        self._button(layout, "Performance / GPU status", client.maintenance.show_performance)
        layout.addWidget(
            QLabel("Active deployment values · pending restart fields are listed above")
        )
        self.deployment = QPlainTextEdit()
        self.deployment.setReadOnly(True)
        layout.addWidget(self.deployment)
        layout.addStretch()

    @staticmethod
    def _button(layout: QVBoxLayout, label: str, slot: Callable) -> QPushButton:
        button = QPushButton(label)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    def clear(self) -> None:
        self.loaded = False
        self.save_button.setEnabled(False)
        self.deployment.clear()
        for field in self.fields.values():
            reset_value(field)
        self.diagnostics.clear()
        self.message.setText("Administrator access required.")

    def load(self) -> None:
        if self.client.role != "admin" or not self.client.token:
            return
        self.save_button.setEnabled(False)

        def done(result: Any) -> None:
            if result:
                self.populate(result)
            else:
                self.message.setText(
                    "Could not load settings. See Live overview status; retry Reload."
                )

        self.client.request("/settings", done=done)

    def _add_schema_field(self, key: str, spec: dict, restart: bool) -> None:
        group = spec.get("section", "Advanced settings")
        if group not in self.extra_forms:
            box = QGroupBox(group)
            self.extra_forms[group] = QFormLayout(box)
            self.extra_layout.addWidget(box)
        form = self.extra_forms[group]
        description = spec.get("description", "")
        field = field_for(spec)
        field.setToolTip(description)
        self.fields[key] = field
        label = QLabel(key.replace("_", " ").title() + (" [restart]" if restart else ""))
        label.setToolTip(description)
        label.setWordWrap(True)
        form.addRow(label, field)
        if description:
            help_text = QLabel(description)
            help_text.setWordWrap(True)
            form.addRow(help_text)

    def populate(self, result: dict) -> None:
        restart_fields = result.get("restart_fields", [])
        for key, spec in result.get("schema", {}).items():
            if key not in self.fields:
                self._add_schema_field(key, spec, key in restart_fields)
        for key, field in self.fields.items():
            set_value(field, result["values"][key])
        self.deployment.setPlainText(
            "\n".join(f"{key}: {value}" for key, value in result["deployment"].items())
        )
        self.message.setText(result["notes"] + "\n" + pending_text(result))
        self.loaded = True
        self.save_button.setEnabled(True)
        self.client.statusBar().showMessage("Settings loaded from backend", 5000)

    def save(self) -> None:
        if not self.loaded or not ask_yes_no(self, "Apply shared settings?", SAVE_WARNING):
            return
        data = {key: get_value(field) for key, field in self.fields.items()}
        self.save_button.setEnabled(False)

        def done(result: Any) -> None:
            self.save_button.setEnabled(True)
            if result:
                self.populate(result)
                self.message.setText("Saved. " + result["notes"] + "\n" + pending_text(result))
            else:
                self.message.setText(
                    "Save failed. Changes were not confirmed; see Live overview status."
                )

        self.client.request("/settings", "PUT", data, done)
