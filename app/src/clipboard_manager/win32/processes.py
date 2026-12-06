"""Executable names of applications that currently have visible windows."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from clipboard_manager.win32 import api

user32 = api.user32
kernel32 = api.kernel32

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_ENUM_PROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def process_name(pid: int) -> str | None:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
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


def running_window_apps() -> list[str]:
    pids: set[int] = set()

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value and pid.value != os.getpid():
                pids.add(pid.value)
        return True

    user32.EnumWindows(_ENUM_PROC(callback), 0)
    names = {name for pid in pids if (name := process_name(pid))}
    return sorted(names, key=str.casefold)
