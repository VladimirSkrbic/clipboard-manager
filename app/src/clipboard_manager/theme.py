"""Windows 11 (Fluent) look: colors derived from the system palette, light and dark mode.

Qt's "windows11" style draws the standard controls; this module adds the
application-specific parts (header, filter chips, item cards). Every rule selects a
widget by objectName, so the native look of all other controls stays untouched.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

DANGER = QColor(196, 43, 28)
SUCCESS = QColor(16, 124, 16)


@dataclass(frozen=True)
class Colors:
    dark: bool
    window: QColor
    surface: QColor  # cards, header
    canvas: QColor  # background behind the cards / images
    text: QColor
    subtle_text: QColor
    border: QColor
    hover: QColor
    accent: QColor
    accent_text: QColor
    accent_soft: QColor  # selected / checked background


def _rgba(color: QColor) -> str:
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def colors() -> Colors:
    palette = QGuiApplication.palette()
    window = palette.color(QPalette.ColorRole.Window)
    dark = window.lightness() < 128
    accent = (
        palette.color(QPalette.ColorRole.Accent)
        if hasattr(QPalette.ColorRole, "Accent")
        else QColor()
    )
    if not accent.isValid():
        accent = palette.color(QPalette.ColorRole.Highlight)
    accent_soft = QColor(accent)
    accent_soft.setAlpha(60 if dark else 38)
    text = palette.color(QPalette.ColorRole.WindowText)
    subtle = QColor(text)
    subtle.setAlpha(150)
    if dark:
        return Colors(
            True,
            window,
            QColor(44, 44, 44),
            QColor(28, 28, 28),
            text,
            subtle,
            QColor(255, 255, 255, 22),
            QColor(255, 255, 255, 18),
            accent,
            QColor(0, 0, 0),
            accent_soft,
        )
    return Colors(
        False,
        window,
        QColor(255, 255, 255),
        QColor(232, 232, 236),
        text,
        subtle,
        QColor(0, 0, 0, 22),
        QColor(0, 0, 0, 12),
        accent,
        QColor(255, 255, 255),
        accent_soft,
    )


def app_stylesheet(c: Colors | None = None) -> str:
    """Styles for the app-specific widgets only (selected by objectName)."""
    c = c or colors()
    return f"""
QWidget#Header {{
    background: {_rgba(c.surface)};
    border-bottom: 1px solid {_rgba(c.border)};
}}
QLabel#AppTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#Hint, QLabel#Meta {{ color: {_rgba(c.subtle_text)}; }}
QWidget#Header QToolButton, QWidget#Toolbar QToolButton {{
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px;
    background: transparent;
}}
QWidget#Header QToolButton:hover, QWidget#Toolbar QToolButton:hover {{
    background: {_rgba(c.hover)};
}}
QWidget#Header QToolButton:checked, QWidget#Toolbar QToolButton:checked {{
    background: {_rgba(c.accent_soft)};
    border: 1px solid {_rgba(c.accent)};
}}
QWidget#Header QToolButton#Status {{
    border: 1px solid {_rgba(c.border)};
    border-radius: 13px;
    padding: 3px 10px 3px 8px;
}}
QToolButton#Chip {{
    border: 1px solid {_rgba(c.border)};
    border-radius: 14px;
    padding: 4px 12px;
    background: {_rgba(c.window)};
}}
QToolButton#Chip:hover {{ background: {_rgba(c.hover)}; }}
QToolButton#Chip:checked {{
    background: {_rgba(c.accent_soft)};
    border: 1px solid {_rgba(c.accent)};
}}
QListView#History {{ background: {_rgba(c.canvas)}; border: none; }}
QWidget#EmptyState {{ background: {_rgba(c.canvas)}; color: {_rgba(c.subtle_text)}; }}
QScrollArea#Canvas {{ background: {_rgba(c.canvas)}; border: none; }}
QScrollArea#Canvas QWidget#qt_scrollarea_viewport {{ background: {_rgba(c.canvas)}; }}
QTextBrowser#Formatted {{
    background: #ffffff;
    color: #000000;
    border: 1px solid {_rgba(c.border)};
    border-radius: 4px;
}}
QPushButton#primary {{
    background: {_rgba(c.accent)};
    color: {_rgba(c.accent_text)};
    border: 1px solid {_rgba(c.accent)};
    border-radius: 6px;
    padding: 5px 14px;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {_rgba(c.accent.lighter(112))}; }}
QPushButton#primary:disabled {{ background: {_rgba(c.hover)}; color: {_rgba(c.subtle_text)}; }}
"""


def refresh_app_stylesheet() -> None:
    """Re-apply the app styles after a theme or accent color change. Setting an unchanged
    stylesheet is skipped, so a palette change caused by it does not loop."""
    app = QApplication.instance()
    if app is None:
        return
    css = app_stylesheet()
    if app.styleSheet() != css:
        app.setStyleSheet(css)
