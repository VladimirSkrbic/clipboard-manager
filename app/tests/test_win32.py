import uuid

from clipboard_manager.win32.single_instance import SingleInstance


def test_second_mutex_reports_running_instance():
    name = rf"Local\ClipboardManager.Test.{uuid.uuid4()}"
    first = SingleInstance(name)
    try:
        assert not first.already_running
        second = SingleInstance(name)
        assert second.already_running
        second.release()
    finally:
        first.release()


def test_input_struct_size():
    import ctypes

    from clipboard_manager.win32.input import INPUT

    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_own_window_is_not_a_paste_target():
    import ctypes
    import os
    from ctypes import wintypes

    from clipboard_manager.win32.input import is_process_elevated, paste_target_candidate

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.CreateWindowExW.argtypes += [wintypes.DWORD] + [ctypes.c_int] * 4
    user32.CreateWindowExW.argtypes += [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE]
    user32.CreateWindowExW.argtypes += [wintypes.LPVOID]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    hwnd = user32.CreateWindowExW(0, "STATIC", "t", 0, 0, 0, 10, 10, None, None, None, None)
    try:
        assert hwnd
        assert paste_target_candidate(0) == 0
        assert paste_target_candidate(hwnd) == 0  # our own process
    finally:
        user32.DestroyWindow(hwnd)
    assert is_process_elevated(os.getpid()) in (True, False)
