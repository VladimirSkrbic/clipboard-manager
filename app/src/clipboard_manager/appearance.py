"""Theme (Light / Dark / Follow Windows)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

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
    # The Windows 11 style supports dark mode; the older Windows style (Windows 10) does
    # not, so Fusion is used there while the scheme is dark.
    dark = hints.colorScheme() == Qt.ColorScheme.Dark
    wanted = _native_style if (_native_style == "windows11" or not dark) else "fusion"
    if app.style().name() != wanted:
        app.setStyle(wanted)
