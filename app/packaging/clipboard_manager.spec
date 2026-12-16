# PyInstaller spec for DCXI ClipboardManager.
# CM_ONEFILE=1 builds the single EXE, otherwise the onedir variant (zipped as portable).
# CM_BUILD_DIR must point to the build folder that holds app.ico (outside OneDrive).
import os
import re
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

APP_DIR = Path(SPECPATH).parent
REPO_ROOT = APP_DIR.parent
SRC = APP_DIR / "src"
BUILD_DIR = Path(os.environ["CM_BUILD_DIR"])
ONEFILE = os.environ.get("CM_ONEFILE") == "1"

init_text = (SRC / "clipboard_manager" / "__init__.py").read_text(encoding="utf-8")
VERSION = re.search(r'__version__ = "([^"]+)"', init_text).group(1)
VERSION_TUPLE = tuple(int(p) for p in VERSION.split(".")) + (0,) * (4 - len(VERSION.split(".")))

version_file = BUILD_DIR / "version_info.txt"
version_file.write_text(
    str(
        VSVersionInfo(
            ffi=FixedFileInfo(filevers=VERSION_TUPLE, prodvers=VERSION_TUPLE),
            kids=[
                StringFileInfo(
                    [
                        StringTable(
                            "040904B0",
                            [
                                StringStruct("FileDescription", "DCXI ClipboardManager"),
                                StringStruct("FileVersion", VERSION),
                                StringStruct("LegalCopyright", "Vladimir Skrbic"),
                                StringStruct("InternalName", "DCXI-ClipboardManager"),
                                StringStruct("OriginalFilename", "DCXI-ClipboardManager.exe"),
                                StringStruct("ProductName", "DCXI ClipboardManager"),
                                StringStruct("ProductVersion", VERSION),
                            ],
                        )
                    ]
                ),
                VarFileInfo([VarStruct("Translation", [1033, 1200])]),
            ],
        )
    ),
    encoding="utf-8",
)

EXCLUDED_MODULES = [
    "tkinter",
    "unittest",
    "pydoc",
    "PySide6.QtNetwork",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtDBus",
    "PySide6.QtXml",
    "PySide6.QtConcurrent",
    "PySide6.QtPrintSupport",
    "PySide6.QtDesigner",
    "PySide6.QtUiTools",
    "PySide6.QtHelp",
]

# Qt binaries and plugins the app does not use.
EXCLUDED_BINARY_PARTS = (
    "opengl32sw",
    "qt6network",
    "qt6qml",
    "qt6quick",
    "qt6pdf",
    "qt6svg",
    "qt6opengl",
    "qt6sql",
    "qt6test",
    "qt6dbus",
    "qt6virtualkeyboard",
    "qsvg",
    "qpdf",
    "qtvirtualkeyboard",
    "networkinformation",
    "qcertonlybackend",
    "qschannelbackend",
    "qopensslbackend",
)


def _keep(entry) -> bool:
    dest = entry[0].replace("\\", "/").lower()
    if "/translations/" in dest or dest.endswith(".qm"):
        return False
    name = dest.rsplit("/", 1)[-1]
    return not any(part in name for part in EXCLUDED_BINARY_PARTS)


datas = copy_metadata("PySide6_Essentials") + copy_metadata("shiboken6")
datas.append((str(REPO_ROOT / "THIRD-PARTY-NOTICES.md"), "."))

a = Analysis(
    [str(Path(SPECPATH) / "launcher.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDED_MODULES,
    noarchive=False,
    optimize=1,
)
a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe_options = dict(
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    uac_admin=False,
    icon=str(BUILD_DIR / "app.ico"),
    version=str(version_file),
)

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=f"DCXI-ClipboardManager-{VERSION}",
        runtime_tmpdir=None,
        **exe_options,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="DCXI-ClipboardManager",
        **exe_options,
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="DCXI-ClipboardManager")
