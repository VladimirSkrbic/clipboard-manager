"""Shared QActions: the same objects are used in the tray menu and in the window menus."""

from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction


class AppActions(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.open_history = QAction("Open Clipboard History", self)
        self.pause_monitoring = QAction("Pause Clipboard Monitoring", self)
        self.resume_monitoring = QAction("Resume Clipboard Monitoring", self)
        self.clear_history = QAction("Clear History...", self)
        self.settings = QAction("Settings...", self)
        self.about = QAction("About Clipboard Manager", self)
        self.exit = QAction("Exit", self)

    def set_paused(self, paused: bool) -> None:
        self.pause_monitoring.setVisible(not paused)
        self.resume_monitoring.setVisible(paused)
