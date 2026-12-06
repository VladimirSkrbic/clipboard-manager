"""Unhandled exceptions: written to the log and shown in a dialog that points to the log."""

from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from clipboard_manager import APP_NAME

log = logging.getLogger(__name__)

_showing = False


def _show_dialog(log_file: Path) -> None:
    global _showing
    if _showing or QApplication.instance() is None:
        return
    _showing = True
    try:
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle(APP_NAME)
        box.setText("An unexpected error occurred. The app keeps running.")
        box.setInformativeText(f"Details were written to the log file:\n{log_file}")
        open_button = box.addButton("Open Log Folder", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is open_button:
            os.startfile(log_file.parent)  # noqa: S606 (opens Explorer on the log folder)
    finally:
        _showing = False


def install_exception_hook(log_file: Path) -> None:
    def hook(exc_type, exc, tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        log.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        _show_dialog(log_file)

    def thread_hook(args: threading.ExceptHookArgs) -> None:
        log.critical(
            "Unhandled exception in thread %s",
            args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = hook
    threading.excepthook = thread_hook
