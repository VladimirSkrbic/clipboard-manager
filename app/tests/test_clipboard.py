"""Tests against the real Windows clipboard. The user's text clipboard is restored."""

import ctypes
import time
from ctypes import wintypes

import pytest
from PySide6.QtGui import QColor, QImage

from clipboard_manager import imaging
from clipboard_manager.capture import FMT_PNG, build_item
from clipboard_manager.history import HistoryService
from clipboard_manager.settings import Settings
from clipboard_manager.win32 import clipboard

HWND_MESSAGE = -3

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]


@pytest.fixture
def hwnd(qapp):
    # Tests run with the offscreen Qt platform, so a real message-only window is needed.
    handle = user32.CreateWindowExW(
        0, "STATIC", "cm-test", 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None
    )
    assert handle, ctypes.get_last_error()
    saved = _read(handle)
    yield handle
    if saved.text is not None:
        _write(handle, [(clipboard.CF_UNICODETEXT, clipboard.encode_unicode_text(saved.text))])
    user32.DestroyWindow(handle)


def _read(hwnd):
    for _ in range(20):
        snapshot = clipboard.read_snapshot(hwnd)
        if snapshot is not None:
            return snapshot
        time.sleep(0.05)
    raise AssertionError("Clipboard stayed locked")


def _write(hwnd, formats, mark_internal=False):
    for _ in range(20):
        if clipboard.write_formats(hwnd, formats, mark_internal):
            return
        time.sleep(0.05)
    raise AssertionError("Clipboard could not be written")


def test_text_and_html_round_trip(hwnd):
    text = "Clipboard test šć \U0001f600\r\nsecond line"
    _write(
        hwnd,
        [
            (clipboard.CF_UNICODETEXT, clipboard.encode_unicode_text(text)),
            (clipboard.HTML_FORMAT, b"Version:0.9\r\n<b>x</b>"),
        ],
    )
    snapshot = _read(hwnd)
    assert snapshot.skip_reason is None
    assert snapshot.text == text
    assert snapshot.html == b"Version:0.9\r\n<b>x</b>"
    assert snapshot.source_app and snapshot.source_app.lower().startswith("python")


def test_internal_marker_is_skipped(hwnd):
    _write(hwnd, [(clipboard.CF_UNICODETEXT, clipboard.encode_unicode_text("x"))], True)
    assert _read(hwnd).skip_reason == "internal"


def test_exclusion_markers_are_respected(hwnd):
    text = [(clipboard.CF_UNICODETEXT, clipboard.encode_unicode_text("secret"))]
    _write(hwnd, [*text, (clipboard.EXCLUDE_MONITOR_FORMAT, b"\x00")])
    assert _read(hwnd).skip_reason == "excluded by source"
    _write(hwnd, [*text, (clipboard.CAN_INCLUDE_IN_HISTORY_FORMAT, (0).to_bytes(4, "little"))])
    assert _read(hwnd).skip_reason == "history not allowed by source"
    _write(hwnd, [*text, (clipboard.CAN_INCLUDE_IN_HISTORY_FORMAT, (1).to_bytes(4, "little"))])
    assert _read(hwnd).skip_reason is None


def test_image_round_trip_through_history(hwnd, tmp_path):
    image = QImage(64, 32, QImage.Format.Format_ARGB32)
    image.fill(QColor(0, 128, 255, 200))
    _write(hwnd, [(clipboard.CF_DIBV5, imaging.image_to_dibv5(image))])
    item, reason = build_item(_read(hwnd), Settings())
    assert reason == "ok"
    assert (item.width, item.height) == (64, 32)

    service, _ = HistoryService.open(tmp_path, Settings())
    try:
        result = service.store.add(item, now=1)
        assert service.copy_to_clipboard(result.item_id, hwnd)
        back = _read(hwnd)
        assert back.skip_reason == "internal"
        # Read the PNG we put back without the marker check
        decoded = imaging.png_to_image(service.store.get_formats(result.item_id)[FMT_PNG])
        assert decoded.pixelColor(5, 5) == QColor(0, 128, 255, 200)
    finally:
        service.shutdown()
