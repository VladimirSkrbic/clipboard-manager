"""About dialog: app icon, name, version, author and a one-line description."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from clipboard_manager import APP_AUTHOR, APP_NAME, __version__
from clipboard_manager.icons import make_icon

DESCRIPTION = "A lightweight, local-only clipboard history for Windows."


def about_html() -> str:
    return (
        f"<p style='font-size:12pt; font-weight:600; margin-bottom:8px'>{APP_NAME}</p>"
        f"<p>Version {__version__}</p>"
        f"<p>Author: {APP_AUTHOR}</p>"
        f"<p>{DESCRIPTION}</p>"
    )


def about_dialog(parent: QWidget | None = None) -> QMessageBox:
    box = QMessageBox(parent)
    box.setWindowTitle(f"About {APP_NAME}")
    box.setWindowIcon(make_icon())
    box.setIconPixmap(make_icon().pixmap(64, 64))
    box.setText(about_html())
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    return box
