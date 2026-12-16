"""Shell shortcuts (.lnk) through the IShellLinkW COM interface, and the autostart shortcut
in the user's Startup folder (no registry writes)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from ctypes import wintypes
from pathlib import Path

from clipboard_manager import APP_NAME, LEGACY_APP_NAME

log = logging.getLogger(__name__)

ole32 = ctypes.WinDLL("ole32")
shell32 = ctypes.WinDLL("shell32")

HRESULT = ctypes.c_long
CLSCTX_INPROC_SERVER = 0x1
COINIT_APARTMENTTHREADED = 0x2
STGM_READ = 0x0
SLGP_RAWPATH = 0x4
MAX_PATH = 260

AUTOSTART_NAME = f"{APP_NAME}.lnk"
LEGACY_AUTOSTART_NAME = f"{LEGACY_APP_NAME}.lnk"  # before the rename


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, text: str) -> GUID:
        import uuid

        u = uuid.UUID(text)
        return cls(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))


CLSID_SHELL_LINK = GUID.parse("00021401-0000-0000-C000-000000000046")
IID_ISHELL_LINK_W = GUID.parse("000214F9-0000-0000-C000-000000000046")
IID_IPERSIST_FILE = GUID.parse("0000010B-0000-0000-C000-000000000046")
FOLDERID_STARTUP = GUID.parse("B97D20BB-F46A-4C97-BA10-5E3608430854")

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.CoInitializeEx.restype = HRESULT
ole32.CoUninitialize.argtypes = []
ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
]
ole32.CoCreateInstance.restype = HRESULT
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
shell32.SHGetKnownFolderPath.argtypes = [
    ctypes.POINTER(GUID),
    wintypes.DWORD,
    wintypes.HANDLE,
    ctypes.POINTER(ctypes.c_wchar_p),
]
shell32.SHGetKnownFolderPath.restype = HRESULT

# vtable indexes
_RELEASE = 2
_SL_GET_PATH = 3
_SL_GET_ARGUMENTS = 10
_SL_SET_DESCRIPTION = 7
_SL_SET_WORKING_DIRECTORY = 9
_SL_SET_ARGUMENTS = 11
_SL_SET_ICON_LOCATION = 17
_SL_SET_PATH = 20
_UNK_QUERY_INTERFACE = 0
_PF_LOAD = 5
_PF_SAVE = 6


class ShortcutError(OSError):
    pass


def _call(obj: ctypes.c_void_p, index: int, argtypes: list, *args) -> int:
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, *argtypes)
    return prototype(vtable[index])(obj, *args)


def _release(obj: ctypes.c_void_p) -> None:
    if obj:
        vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtable[_RELEASE])(obj)


def _check(hr: int, what: str) -> None:
    if hr < 0:
        raise ShortcutError(f"{what} failed (HRESULT 0x{hr & 0xFFFFFFFF:08X})")


class _Com:
    def __enter__(self):
        hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        self._uninit = hr in (0, 1)  # S_OK / S_FALSE; Qt may have initialised it already
        return self

    def __exit__(self, *exc):
        if self._uninit:
            ole32.CoUninitialize()


def _open_link() -> tuple[ctypes.c_void_p, ctypes.c_void_p]:
    link = ctypes.c_void_p()
    _check(
        ole32.CoCreateInstance(
            ctypes.byref(CLSID_SHELL_LINK),
            None,
            CLSCTX_INPROC_SERVER,
            ctypes.byref(IID_ISHELL_LINK_W),
            ctypes.byref(link),
        ),
        "CoCreateInstance(ShellLink)",
    )
    persist = ctypes.c_void_p()
    hr = _call(
        link,
        _UNK_QUERY_INTERFACE,
        [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
        ctypes.byref(IID_IPERSIST_FILE),
        ctypes.byref(persist),
    )
    if hr < 0:
        _release(link)
        _check(hr, "QueryInterface(IPersistFile)")
    return link, persist


def create_shortcut(
    path: Path, target: str, arguments: str = "", working_dir: str = "", description: str = ""
) -> None:
    with _Com():
        link, persist = _open_link()
        try:
            _check(_call(link, _SL_SET_PATH, [wintypes.LPCWSTR], target), "SetPath")
            _check(_call(link, _SL_SET_ARGUMENTS, [wintypes.LPCWSTR], arguments), "SetArguments")
            _check(
                _call(link, _SL_SET_WORKING_DIRECTORY, [wintypes.LPCWSTR], working_dir),
                "SetWorkingDirectory",
            )
            _check(
                _call(link, _SL_SET_DESCRIPTION, [wintypes.LPCWSTR], description),
                "SetDescription",
            )
            _check(
                _call(link, _SL_SET_ICON_LOCATION, [wintypes.LPCWSTR, ctypes.c_int], target, 0),
                "SetIconLocation",
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            _check(
                _call(persist, _PF_SAVE, [wintypes.LPCWSTR, wintypes.BOOL], str(path), True),
                "IPersistFile.Save",
            )
        finally:
            _release(persist)
            _release(link)


def read_shortcut(path: Path) -> tuple[str, str]:
    """Return (target, arguments) of a shortcut."""
    with _Com():
        link, persist = _open_link()
        try:
            _check(
                _call(persist, _PF_LOAD, [wintypes.LPCWSTR, wintypes.DWORD], str(path), STGM_READ),
                "IPersistFile.Load",
            )
            target = ctypes.create_unicode_buffer(32768)
            _check(
                _call(
                    link,
                    _SL_GET_PATH,
                    [wintypes.LPWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD],
                    target,
                    len(target),
                    None,
                    SLGP_RAWPATH,
                ),
                "GetPath",
            )
            args = ctypes.create_unicode_buffer(32768)
            _check(
                _call(link, _SL_GET_ARGUMENTS, [wintypes.LPWSTR, ctypes.c_int], args, len(args)),
                "GetArguments",
            )
            return target.value, args.value
        finally:
            _release(persist)
            _release(link)


# Autostart -----------------------------------------------------------------------------


def startup_folder() -> Path:
    path_ptr = ctypes.c_wchar_p()
    hr = shell32.SHGetKnownFolderPath(
        ctypes.byref(FOLDERID_STARTUP), 0, None, ctypes.byref(path_ptr)
    )
    try:
        if hr >= 0 and path_ptr.value:
            return Path(path_ptr.value)
    finally:
        raw = ctypes.cast(path_ptr, ctypes.c_void_p).value
        if raw:
            ole32.CoTaskMemFree(raw)
    appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def launch_command() -> tuple[str, str, str]:
    """(target, arguments, working directory) that start this app."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, "", str(Path(exe).parent)
    src = Path(__file__).resolve().parents[2]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pythonw if pythonw.exists() else sys.executable)
    return exe, "-m clipboard_manager", str(src)


class Autostart:
    def __init__(self, folder: Path | None = None) -> None:
        folder = folder or startup_folder()
        self.path = folder / AUTOSTART_NAME
        self.legacy_path = folder / LEGACY_AUTOSTART_NAME

    def is_enabled(self) -> bool:
        return self.path.exists()

    def enable(self) -> None:
        target, args, workdir = launch_command()
        create_shortcut(self.path, target, args, workdir, APP_NAME)
        log.info("Autostart shortcut created")

    def disable(self) -> None:
        for path in (self.path, self.legacy_path):
            if path.exists():
                path.unlink()
                log.info("Autostart shortcut removed")

    def refresh(self) -> None:
        """Point an existing shortcut to the running EXE (a new version has a new name)."""
        if self.legacy_path.exists():
            # Shortcut of a version before the rename: replace it with one under the new name.
            self.enable()
            self.legacy_path.unlink()
            log.info("Autostart shortcut renamed")
            return
        if not self.is_enabled():
            return
        target, args, _workdir = launch_command()
        try:
            current = read_shortcut(self.path)
        except OSError:
            current = ("", "")
        if os.path.normcase(current[0]) != os.path.normcase(target) or current[1] != args:
            self.enable()
            log.info("Autostart shortcut updated to the running version")
