"""Settings dialog (General tab; the remaining tabs follow in a later version)."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME
from clipboard_manager.settings import DEFAULT_HOTKEY, Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} Settings")
        self.setMinimumWidth(420)

        tabs = QTabWidget()
        general = QWidget()
        form = QFormLayout(general)

        self.hotkey_edit = QKeySequenceEdit(QKeySequence(settings.global_hotkey))
        self.hotkey_edit.setMaximumSequenceLength(1)
        reset = QPushButton("Reset")
        reset.setToolTip(f"Reset to {DEFAULT_HOTKEY}")
        reset.clicked.connect(lambda: self.hotkey_edit.setKeySequence(QKeySequence(DEFAULT_HOTKEY)))
        row = QHBoxLayout()
        row.addWidget(self.hotkey_edit, 1)
        row.addWidget(reset)
        form.addRow("Global keyboard shortcut:", row)
        hint = QLabel("Opens the clipboard history from any application.")
        hint.setStyleSheet("color: palette(placeholder-text);")
        form.addRow("", hint)

        self.default_action = QComboBox()
        self.default_action.addItem("Copy (paste yourself with Ctrl+V)", "copy")
        self.default_action.addItem("Paste into the previous application", "paste")
        self.default_action.setCurrentIndex(
            max(0, self.default_action.findData(settings.default_action))
        )
        form.addRow("Default action:", self.default_action)
        self.close_after_select = QCheckBox("Close window after selecting an item")
        self.close_after_select.setChecked(settings.close_after_select)
        form.addRow("", self.close_after_select)
        tabs.addTab(general, "General")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

    def apply_to(self, settings: Settings) -> None:
        """Copy the edited values (except the hotkey, which is checked separately)."""
        settings.default_action = self.default_action.currentData()
        settings.close_after_select = self.close_after_select.isChecked()

    def hotkey_text(self) -> str:
        return self.hotkey_edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
