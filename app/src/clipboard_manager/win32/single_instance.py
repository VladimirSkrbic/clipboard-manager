"""Single-instance guard (named mutex) and a way to wake up the running instance."""

from __future__ import annotations

import logging
from ctypes import byref, wintypes

from clipboard_manager.win32 import api

log = logging.getLogger(__name__)

MUTEX_NAME = r"Local\ClipboardManager.SingleInstance"
MESSAGE_WINDOW_TITLE = "ClipboardManager.MessageWindow"
SHOW_HISTORY_MESSAGE_NAME = "ClipboardManager.ShowHistory"


class SingleInstance:
    def __init__(self, name: str = MUTEX_NAME) -> None:
        self._handle = api.kernel32.CreateMutexW(None, False, name)
        error = api.last_error()
        if not self._handle:
            log.warning("CreateMutexW failed (error %s)", error)
        self.already_running = error == api.ERROR_ALREADY_EXISTS

    def release(self) -> None:
        if self._handle:
            api.kernel32.CloseHandle(self._handle)
            self._handle = None


def show_history_message_id() -> int:
    return api.user32.RegisterWindowMessageW(SHOW_HISTORY_MESSAGE_NAME)


def notify_running_instance() -> bool:
    """Ask the already running instance to open its history window."""
    hwnd = api.user32.FindWindowW(None, MESSAGE_WINDOW_TITLE)
    if not hwnd:
        log.info("Running instance window not found")
        return False
    pid = wintypes.DWORD()
    api.user32.GetWindowThreadProcessId(hwnd, byref(pid))
    if pid.value:
        # Our process was started by the user, so it may pass foreground rights on.
        api.user32.AllowSetForegroundWindow(pid.value)
    return bool(api.user32.PostMessageW(hwnd, show_history_message_id(), 0, 0))
