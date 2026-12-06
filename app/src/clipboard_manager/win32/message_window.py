"""Hidden native window that receives Win32 messages (hotkey, wake-up, later clipboard).

Messages are picked up with a Qt native event filter and dispatched to handlers by
message id. The window is never shown.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, Qt
from PySide6.QtWidgets import QWidget

from clipboard_manager.win32.single_instance import MESSAGE_WINDOW_TITLE

log = logging.getLogger(__name__)

MessageHandler = Callable[[wintypes.MSG], None]


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, owner: MessageWindow) -> None:
        super().__init__()
        self._owner = owner

    def nativeEventFilter(self, event_type, message):  # noqa: N802 (Qt API name)
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.hWnd == self._owner.hwnd:
                handler = self._owner.handlers.get(msg.message)
                if handler is not None:
                    try:
                        handler(msg)
                    except Exception:
                        log.exception("Error while handling window message 0x%04X", msg.message)
                    return True, 0
        return False, 0


class MessageWindow:
    def __init__(self) -> None:
        self._widget = QWidget(None, Qt.WindowType.Tool)
        self._widget.setWindowTitle(MESSAGE_WINDOW_TITLE)
        self._widget.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.hwnd = int(self._widget.winId())
        self.handlers: dict[int, MessageHandler] = {}
        self._filter = _Filter(self)
        QCoreApplication.instance().installNativeEventFilter(self._filter)

    def on(self, message_id: int, handler: MessageHandler) -> None:
        self.handlers[message_id] = handler

    def close(self) -> None:
        app = QCoreApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filter)
        self._widget.deleteLater()
