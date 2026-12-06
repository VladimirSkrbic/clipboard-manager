"""Entry point."""

from __future__ import annotations

import logging
import sys

from clipboard_manager import APP_ID, APP_NAME, __version__
from clipboard_manager.logging_setup import setup_logging
from clipboard_manager.paths import AppPaths

log = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    paths = AppPaths.default()
    paths.ensure()
    setup_logging(paths.log_file)
    log.info("Starting %s %s", APP_NAME, __version__)

    from clipboard_manager.win32.single_instance import SingleInstance, notify_running_instance

    instance = SingleInstance()
    if instance.already_running:
        log.info("Another instance is running; asking it to open the history")
        notify_running_instance()
        return 0

    from PySide6.QtWidgets import QApplication

    from clipboard_manager.controller import AppController
    from clipboard_manager.errors import install_exception_hook
    from clipboard_manager.settings import load_settings
    from clipboard_manager.win32.api import set_app_user_model_id

    set_app_user_model_id(APP_ID)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    install_exception_hook(paths.log_file)

    settings = load_settings(paths.settings_file)
    controller = AppController(app, settings, paths)
    try:
        if not controller.start():
            return 0
        return app.exec()
    finally:
        controller.shutdown()
        instance.release()
        log.info("Stopped")
