"""Raw Win32 clipboard access: listener, reading selected formats, writing items.

Only a fixed set of formats is read. Content marked by its source as not meant for
clipboard history is skipped. Items written by this app carry a private marker format so
the monitor can ignore them.
"""

from __future__ import annotations

import ctypes
import logging
import os
import time
from ctypes import wintypes
from dataclasses import dataclass, field

from clipboard_manager.win32 import api

log = logging.getLogger(__name__)

user32 = api.user32
kernel32 = api.kernel32

WM_CLIPBOARDUPDATE = 0x031D

CF_UNICODETEXT = 13
CF_DIB = 8
CF_DIBV5 = 17

GMEM_MOVEABLE = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Registered format names
HTML_FORMAT = "HTML Format"
RTF_FORMAT = "Rich Text Format"
PNG_FORMAT = "PNG"
CSV_FORMAT = "Csv"
EXCLUDE_MONITOR_FORMAT = "ExcludeClipboardContentFromMonitorProcessing"
CAN_INCLUDE_IN_HISTORY_FORMAT = "CanIncludeInClipboardHistory"
VIEWER_IGNORE_FORMAT = "Clipboard Viewer Ignore"
INTERNAL_MARKER_FORMAT = "ClipboardManager.Internal"

# Safety ceiling for a single raw format (the user limit is applied after conversion).
MAX_RAW_FORMAT_BYTES = 512 * 1024 * 1024

user32.AddClipboardFormatListener.argtypes = [wintypes.HWND]
user32.AddClipboardFormatListener.restype = wintypes.BOOL
user32.RemoveClipboardFormatListener.argtypes = [wintypes.HWND]
user32.RemoveClipboardFormatListener.restype = wintypes.BOOL
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.GetClipboardOwner.argtypes = []
user32.GetClipboardOwner.restype = wintypes.HWND

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

_format_ids: dict[str, int] = {}


def format_id(name: str) -> int:
    fid = _format_ids.get(name)
    if fid is None:
        fid = user32.RegisterClipboardFormatW(name)
        _format_ids[name] = fid
    return fid


def add_listener(hwnd: int) -> bool:
    return bool(user32.AddClipboardFormatListener(hwnd))


def remove_listener(hwnd: int) -> None:
    user32.RemoveClipboardFormatListener(hwnd)


def sequence_number() -> int:
    return int(user32.GetClipboardSequenceNumber())


@dataclass
class RawSnapshot:
    """What was read from the clipboard, before any conversion."""

    sequence: int
    skip_reason: str | None = None
    text: str | None = None
    html: bytes | None = None
    rtf: bytes | None = None
    csv: bytes | None = None
    png: bytes | None = None
    dib: bytes | None = None
    source_app: str | None = None
    oversized_formats: list[str] = field(default_factory=list)


def _read_global(handle: int, oversized: list[str], name: str) -> bytes | None:
    if not handle:
        return None
    size = kernel32.GlobalSize(handle)
    if size == 0:
        return None
    if size > MAX_RAW_FORMAT_BYTES:
        oversized.append(name)
        return None
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        return None
    try:
        return ctypes.string_at(ptr, size)
    finally:
        kernel32.GlobalUnlock(handle)


def _available_formats() -> set[int]:
    formats: set[int] = set()
    fmt = user32.EnumClipboardFormats(0)
    while fmt:
        formats.add(fmt)
        fmt = user32.EnumClipboardFormats(fmt)
    return formats


def owner_process_name() -> str | None:
    """Executable name of the clipboard owner, or None when it cannot be identified."""
    hwnd = user32.GetClipboardOwner()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return None
        return os.path.basename(buf.value) or None
    finally:
        kernel32.CloseHandle(handle)


def try_open(hwnd: int) -> bool:
    return bool(user32.OpenClipboard(hwnd))


def read_snapshot(hwnd: int) -> RawSnapshot | None:
    """Read the clipboard. Returns None if it is locked by another process right now."""
    if not try_open(hwnd):
        return None
    try:
        snap = RawSnapshot(sequence=sequence_number())
        available = _available_formats()

        if format_id(INTERNAL_MARKER_FORMAT) in available:
            snap.skip_reason = "internal"
            return snap
        if format_id(EXCLUDE_MONITOR_FORMAT) in available:
            snap.skip_reason = "excluded by source"
            return snap
        if format_id(VIEWER_IGNORE_FORMAT) in available:
            snap.skip_reason = "viewer ignore"
            return snap
        include_id = format_id(CAN_INCLUDE_IN_HISTORY_FORMAT)
        if include_id in available:
            data = _read_global(user32.GetClipboardData(include_id), [], "include")
            if data and len(data) >= 4 and int.from_bytes(data[:4], "little") == 0:
                snap.skip_reason = "history not allowed by source"
                return snap

        snap.source_app = owner_process_name()
        oversized = snap.oversized_formats

        if CF_UNICODETEXT in available:
            data = _read_global(user32.GetClipboardData(CF_UNICODETEXT), oversized, "text")
            if data:
                text = data.decode("utf-16-le", errors="replace")
                end = text.find("\x00")
                snap.text = text if end < 0 else text[:end]
        for name, attr in (
            (HTML_FORMAT, "html"),
            (RTF_FORMAT, "rtf"),
            (CSV_FORMAT, "csv"),
            (PNG_FORMAT, "png"),
        ):
            fid = format_id(name)
            if fid in available:
                data = _read_global(user32.GetClipboardData(fid), oversized, name)
                if data and attr != "png":
                    # Text formats end at the first NUL; GlobalSize may include padding.
                    end = data.find(b"\x00")
                    data = data if end < 0 else data[:end]
                setattr(snap, attr, data or None)
        if snap.png is None:
            for fid in (CF_DIBV5, CF_DIB):
                if fid in available:
                    snap.dib = _read_global(user32.GetClipboardData(fid), oversized, "dib")
                    if snap.dib:
                        break
        return snap
    finally:
        user32.CloseClipboard()


def _set_data(fmt: int, data: bytes) -> bool:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        return False
    return True  # the system owns the memory now


def open_with_retry(hwnd: int, attempts: int = 10, delay: float = 0.02) -> bool:
    """Another program may hold the clipboard for a moment; try a few times."""
    for attempt in range(attempts):
        if try_open(hwnd):
            return True
        if attempt < attempts - 1:
            time.sleep(delay)
    return False


def write_formats(hwnd: int, formats: list[tuple[int | str, bytes]], mark_internal: bool) -> bool:
    """Replace the clipboard content. Format keys are ids or registered names."""
    if not open_with_retry(hwnd):
        log.warning("Clipboard stayed locked; nothing written")
        return False
    try:
        if not user32.EmptyClipboard():
            return False
        ok = True
        for fmt, data in formats:
            fid = fmt if isinstance(fmt, int) else format_id(fmt)
            ok = _set_data(fid, data) and ok
        if mark_internal:
            _set_data(format_id(INTERNAL_MARKER_FORMAT), b"\x01")
        return ok
    finally:
        user32.CloseClipboard()


def encode_unicode_text(text: str) -> bytes:
    return text.encode("utf-16-le") + b"\x00\x00"
