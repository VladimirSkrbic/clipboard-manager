"""Shared QActions: the same objects are used in the tray menu and in the window menus."""

from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction

from clipboard_manager import APP_NAME


class AppActions(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.open_history = QAction("Open clipboard history", self)
        self.pause_monitoring = QAction("Pause clipboard monitoring", self)
        self.resume_monitoring = QAction("Resume clipboard monitoring", self)
        self.clear_history = QAction("Clear history…", self)
        self.settings = QAction("Settings…", self)
        self.about = QAction(f"About {APP_NAME}", self)
        self.exit = QAction("Exit", self)

    def set_paused(self, paused: bool) -> None:
        self.pause_monitoring.setVisible(not paused)
        self.resume_monitoring.setVisible(paused)
