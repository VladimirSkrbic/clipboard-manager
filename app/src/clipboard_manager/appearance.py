"""Theme (Light / Dark / Follow Windows).

The native "windows11" style draws the controls in both color schemes. Only on Windows 10,
where the native style has no dark mode, Fusion is used while the scheme is dark.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from clipboard_manager.theme import refresh_app_stylesheet

_native_style: str | None = None


def apply_theme(app: QApplication, theme: str) -> None:
    global _native_style
    if _native_style is None:
        _native_style = app.style().name()
    hints = app.styleHints()
    if theme == "dark":
        hints.setColorScheme(Qt.ColorScheme.Dark)
    elif theme == "light":
        hints.setColorScheme(Qt.ColorScheme.Light)
    else:
        hints.unsetColorScheme()
    dark = hints.colorScheme() == Qt.ColorScheme.Dark
    wanted = _native_style if (_native_style == "windows11" or not dark) else "fusion"
    if app.style().name() != wanted:
        app.setStyle(wanted)
    refresh_app_stylesheet()
    # The palette of the new scheme may only arrive with the next events.
    QTimer.singleShot(0, refresh_app_stylesheet)
