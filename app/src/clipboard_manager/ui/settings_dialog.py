"""Settings dialog. Phase 1: General tab with the global shortcut only."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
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
        tabs.addTab(general, "General")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

    def hotkey_text(self) -> str:
        return self.hotkey_edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
