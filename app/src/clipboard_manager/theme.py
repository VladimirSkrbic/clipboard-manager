"""Windows 11 (Fluent) look shared with DCXI ScreenCapture: colors derived from the system
palette (light and dark mode, system accent), icon colors by group, and the styles of
the app-specific widgets.

Qt's "windows11" style draws the standard controls; every rule here selects a widget by
objectName, so the native look of all other controls stays untouched.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

DANGER = QColor(196, 43, 28)
SUCCESS = QColor(16, 124, 16)
PAUSED = QColor(245, 158, 11)


@dataclass(frozen=True)
class Colors:
    dark: bool
    window: QColor
    rail: QColor  # action bar
    surface: QColor  # list pane, panels
    card: QColor  # item cards on the surface
    canvas: QColor  # the desk behind the preview
    text: QColor
    subtle_text: QColor
    border: QColor
    hover: QColor
    accent: QColor
    accent_text: QColor
    accent_soft: QColor  # selected / checked background


# Icon colors by group (light, dark). Commands are grouped by meaning, so they can be
# recognised by color first.
_GROUPS: dict[str, tuple[str, str]] = {
    "image": ("#0D9488", "#2DD4BF"),  # pictures / view: teal
    "link": ("#2563EB", "#60A5FA"),  # links: blue
    "text": ("#9333EA", "#C084FC"),  # text: purple
    "format": ("#9333EA", "#C084FC"),
    "pin": ("#4F46E5", "#818CF8"),  # keep: indigo
    "unpin": ("#4F46E5", "#818CF8"),
    "paste": ("#16A34A", "#4ADE80"),  # output: green
    "save": ("#16A34A", "#4ADE80"),
    "details": ("#0D9488", "#2DD4BF"),
    "pause": ("#CA8A04", "#FACC15"),  # monitoring: amber
    "play": ("#CA8A04", "#FACC15"),
    "delete": ("#DC2626", "#F87171"),  # destructive: red
    "clear": ("#DC2626", "#F87171"),
}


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
            dark=True,
            window=window,
            rail=QColor("#202022"),
            surface=QColor("#28282A"),
            card=QColor("#303033"),
            canvas=QColor("#18181A"),
            text=text,
            subtle_text=subtle,
            border=QColor(255, 255, 255, 22),
            hover=QColor(255, 255, 255, 18),
            accent=accent,
            accent_text=QColor(0, 0, 0),
            accent_soft=accent_soft,
        )
    return Colors(
        dark=False,
        window=window,
        rail=QColor("#F3F3F3"),
        surface=QColor("#FBFBFB"),
        card=QColor("#FFFFFF"),
        canvas=QColor(214, 217, 222),
        text=text,
        subtle_text=subtle,
        border=QColor(0, 0, 0, 26),
        hover=QColor(0, 0, 0, 12),
        accent=accent,
        accent_text=QColor(255, 255, 255),
        accent_soft=accent_soft,
    )


def icon_color(name: str, c: Colors | None = None) -> QColor:
    """The color of icon `name` (by command group); neutral icons use the text color."""
    c = c or colors()
    group = _GROUPS.get(name)
    if group is None:
        return QColor(c.text)
    return QColor(group[1] if c.dark else group[0])


def app_stylesheet(c: Colors | None = None) -> str:
    """Styles for the app-specific widgets only (selected by objectName)."""
    c = c or colors()
    return f"""
QToolBar#Tools {{
    background: {_rgba(c.rail)};
    border: none;
    border-bottom: 1px solid {_rgba(c.border)};
    padding: 4px 6px;
    spacing: 2px;
}}
QToolBar#Tools::separator {{
    background: {_rgba(c.border)};
    width: 1px;
    margin: 6px 6px;
}}
QToolBar#Tools QToolButton, QWidget#Toolbar QToolButton {{
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px;
    background: transparent;
}}
QToolBar#Tools QToolButton:hover, QWidget#Toolbar QToolButton:hover {{
    background: {_rgba(c.hover)};
}}
QToolBar#Tools QToolButton:checked, QWidget#Toolbar QToolButton:checked {{
    background: {_rgba(c.accent_soft)};
    border: 1px solid {_rgba(c.accent)};
}}
QToolBar#Tools QToolButton:disabled {{
    color: {_rgba(c.subtle_text)};
    background: transparent;
    border: 1px solid transparent;
}}
QToolBar#Tools QToolButton#primary {{
    background: {_rgba(c.accent)};
    color: {_rgba(c.accent_text)};
    border: 1px solid {_rgba(c.accent)};
    padding: 5px 12px;
    font-weight: 600;
}}
QToolBar#Tools QToolButton#primary:hover {{ background: {_rgba(c.accent.lighter(112))}; }}
QToolBar#Tools QToolButton#primary:disabled {{
    background: {_rgba(c.hover)};
    border: 1px solid transparent;
    color: {_rgba(c.subtle_text)};
}}
QWidget#Library {{ background: {_rgba(c.surface)}; }}
QSplitter#Main::handle {{ background: {_rgba(c.border)}; }}
QLabel#PanelTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#Hint, QLabel#Meta {{ color: {_rgba(c.subtle_text)}; }}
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
QListView#History {{ background: {_rgba(c.surface)}; border: none; }}
QWidget#EmptyState {{ background: {_rgba(c.surface)}; color: {_rgba(c.subtle_text)}; }}
QScrollArea#Desk {{ background: {_rgba(c.canvas)}; border: none; }}
QScrollArea#Desk QWidget#qt_scrollarea_viewport {{ background: {_rgba(c.canvas)}; }}
QLabel#DeskHint {{ color: {_rgba(c.subtle_text)}; }}
QScrollArea#Canvas {{ background: {_rgba(c.canvas)}; border: none; }}
QScrollArea#Canvas QWidget#qt_scrollarea_viewport {{ background: {_rgba(c.canvas)}; }}
QTextBrowser#Page, QTextBrowser#Formatted {{
    background: #ffffff;
    color: #000000;
    border: none;
}}
QTextBrowser#Formatted {{ border: 1px solid {_rgba(c.border)}; border-radius: 4px; }}
QStatusBar#StatusBar {{
    background: {_rgba(c.rail)};
    border-top: 1px solid {_rgba(c.border)};
}}
QStatusBar#StatusBar::item {{ border: none; }}
QStatusBar#StatusBar QLabel {{ color: {_rgba(c.subtle_text)}; padding: 0 6px; }}
QToolButton#Status {{
    border: 1px solid {_rgba(c.border)};
    border-radius: 11px;
    padding: 2px 10px 2px 8px;
    background: transparent;
}}
QToolButton#Status:hover {{ background: {_rgba(c.hover)}; }}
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
