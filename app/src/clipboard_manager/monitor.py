"""Clipboard monitor: WM_CLIPBOARDUPDATE listener with debounce and retry on a locked
clipboard. Runs on the UI thread; it only copies raw bytes, conversion happens later."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from clipboard_manager.win32 import clipboard
from clipboard_manager.win32.message_window import MessageWindow

log = logging.getLogger(__name__)

WM_POWERBROADCAST = 0x0218
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012

DEBOUNCE_MS = 80
RETRY_DELAYS_MS = (50, 100, 200, 400, 800, 1600)


class ClipboardMonitor(QObject):
    snapshot_ready = Signal(object)  # RawSnapshot

    def __init__(self, messages: MessageWindow, is_paused: Callable[[], bool]) -> None:
        super().__init__()
        self._messages = messages
        self._hwnd = messages.hwnd
        self._is_paused = is_paused
        self._last_sequence = 0
        self._attempt = 0
        self._listening = False

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._read)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._read)

        messages.on(clipboard.WM_CLIPBOARDUPDATE, self._on_clipboard_update)
        messages.on(WM_POWERBROADCAST, self._on_power)

    def start(self) -> None:
        # Content that was on the clipboard before start is not recorded.
        self._last_sequence = clipboard.sequence_number()
        self._listening = clipboard.add_listener(self._hwnd)
        if not self._listening:
            log.error("AddClipboardFormatListener failed")

    def stop(self) -> None:
        self._debounce.stop()
        self._retry.stop()
        if self._listening:
            clipboard.remove_listener(self._hwnd)
            self._listening = False

    def resync(self) -> None:
        """Forget changes made so far (used when monitoring is resumed)."""
        self._debounce.stop()
        self._retry.stop()
        self._last_sequence = clipboard.sequence_number()

    def _on_clipboard_update(self, _msg) -> None:
        if self._is_paused():
            self._last_sequence = clipboard.sequence_number()
            return
        self._attempt = 0
        self._retry.stop()
        self._debounce.start(DEBOUNCE_MS)

    def _on_power(self, msg) -> None:
        if msg.wParam in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND):
            log.info("Resumed from sleep; re-attaching the clipboard listener")
            if self._listening:
                clipboard.remove_listener(self._hwnd)
            self._listening = clipboard.add_listener(self._hwnd)
            if not self._is_paused():
                self._attempt = 0
                self._debounce.start(DEBOUNCE_MS)

    def _read(self) -> None:
        if self._is_paused():
            return
        sequence = clipboard.sequence_number()
        if sequence == self._last_sequence:
            return
        try:
            snapshot = clipboard.read_snapshot(self._hwnd)
        except Exception:
            log.exception("Reading the clipboard failed")
            self._last_sequence = sequence
            return
        if snapshot is None:
            if self._attempt < len(RETRY_DELAYS_MS):
                self._retry.start(RETRY_DELAYS_MS[self._attempt])
                self._attempt += 1
            else:
                log.warning("Clipboard stayed locked; change skipped")
                self._last_sequence = sequence
            return
        self._attempt = 0
        self._last_sequence = snapshot.sequence
        if snapshot.oversized_formats:
            log.info("Skipped oversized formats: %s", ", ".join(snapshot.oversized_formats))
        self.snapshot_ready.emit(snapshot)
