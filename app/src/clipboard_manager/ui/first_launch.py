"""First launch: what the app does, privacy notice, monitoring, shortcut and autostart."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from clipboard_manager import APP_NAME


def _section(title: str, text: str) -> QWidget:
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    heading = QLabel(title)
    font = heading.font()
    font.setWeight(QFont.Weight.DemiBold)
    heading.setFont(font)
    body = QLabel(text)
    body.setWordWrap(True)
    body.setTextFormat(Qt.TextFormat.RichText)
    layout.addWidget(heading)
    layout.addWidget(body)
    return widget


class FirstLaunchDialog(QDialog):
    def __init__(self, hotkey_text: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Welcome to {APP_NAME}")
        self.setMinimumWidth(520)

        title = QLabel(f"Welcome to {APP_NAME}")
        title.setObjectName("AppTitle")

        what = _section(
            "What it does",
            f"{APP_NAME} runs in the background and keeps a history of what you copy: "
            "text, links, formatted text and images. Find an item again and copy or paste "
            "it with one click. Pinned items are kept until you remove them.",
        )
        privacy = _section(
            "Your data and privacy",
            "The clipboard can contain passwords, tokens and personal or business data. "
            "<ul style='margin-left:-20px'>"
            "<li>The history is stored <b>only on this computer</b>, encrypted, and only your "
            "Windows account can read it. Nothing is sent anywhere.</li>"
            "<li>Content that programs mark as private (for example password managers) is not "
            "recorded. Other confidential data cannot always be recognised automatically.</li>"
            "<li>You can pause monitoring, exclude programs and delete the history at any "
            "time in Settings.</li></ul>",
        )
        if hotkey_text:
            shortcut_text = (
                f"Press <b>{hotkey_text}</b> anywhere, or click the tray icon, to open the "
                "history. You can change the shortcut in Settings."
            )
        else:
            shortcut_text = (
                "The default shortcut is already used by another program. Open the history "
                "with the tray icon and choose a different shortcut in Settings."
            )
        shortcut = _section("Opening the history", shortcut_text)

        self.monitoring = QCheckBox("Start clipboard monitoring now")
        self.monitoring.setChecked(True)
        self.autostart = QCheckBox("Start automatically with Windows")
        self.autostart.setChecked(False)

        exit_button = QPushButton("Exit")
        exit_button.clicked.connect(self.reject)
        start_button = QPushButton("Start")
        start_button.setObjectName("primary")
        start_button.setDefault(True)
        start_button.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(exit_button)
        buttons.addWidget(start_button)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(what)
        layout.addWidget(privacy)
        layout.addWidget(shortcut)
        layout.addWidget(self.monitoring)
        layout.addWidget(self.autostart)
        layout.addLayout(buttons)

    def monitoring_requested(self) -> bool:
        return self.monitoring.isChecked()

    def autostart_requested(self) -> bool:
        return self.autostart.isChecked()
