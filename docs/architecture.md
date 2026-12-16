# Architecture

## Overview

DCXI ClipboardManager is a single-process Python 3.13 application with a Qt 6 Widgets UI
(PySide6-Essentials). Win32 functionality is accessed through `ctypes` (no pywin32). It is
packaged with PyInstaller as a single EXE and as a portable ZIP.

```
                +-------------------+
 Win32 messages |  MessageWindow    |  hidden native window + Qt native event filter
 ─────────────► |  (WM_HOTKEY,      |
                |   WM_CLIPBOARD-   |
                |   UPDATE, ...)    |
                +---------+---------+
                          │
                +---------▼---------+      +----------------+
                |   AppController   |─────►|  MainWindow    |  history UI
                |                   |      +----------------+
                |                   |─────►|  Tray icon     |  QSystemTrayIcon + QMenu
                |                   |      +----------------+
                |                   |─────►|  Settings      |  JSON, validated on load
                +---------+---------+      +----------------+
                          │
                +---------▼---------+
                |  History store    |  SQLite (WAL) + AES-256-GCM, key protected by DPAPI
                +-------------------+
```

## Modules

| Module | Responsibility | Status |
|---|---|---|
| `main.py` | Entry point: logging, single instance, QApplication, controller | done |
| `controller.py` | Wires tray, window, hotkey, settings; owns app state | done (phase 1) |
| `actions.py` | Shared `QAction`s used by both tray menu and window menus | done |
| `settings.py` | Settings dataclass, JSON load with per-field validation, atomic save | done |
| `paths.py` | Locations under `%LOCALAPPDATA%\DCXI ClipboardManager` | done |
| `logging_setup.py` | Rotating log (1 MB x 5); never logs clipboard content | done |
| `errors.py` | Unhandled exceptions → log + dialog pointing to the log | done |
| `icons.py` | App and tray icon drawn with QPainter; ICO writer used by the build | done |
| `theme.py` | Colors derived from the system palette (rail, surface, card, desk canvas); icon colors by group; styles for app-specific widgets (by objectName) | done |
| `ui/icons.py` | Line icons drawn in code (24 px grid, 1.6 px stroke), tinted per group (`theme.icon_color`) | done |
| `ui/toast.py` | Short "Copied" message over the window, without taking the focus | done |
| `win32/api.py` | ctypes declarations | done |
| `win32/single_instance.py` | Named mutex `Local\ClipboardManager.SingleInstance`; wakes the running instance | done |
| `win32/hotkey.py` | Shortcut parsing, `RegisterHotKey` | done |
| `win32/message_window.py` | Hidden native window, message dispatch | done |
| `win32/clipboard.py` | Clipboard listener, reading selected formats, exclusion markers, writing items with the internal marker, source process name | done |
| `win32/crypto.py` | DPAPI key protection, AES-256-GCM via CNG | done |
| `monitor.py` | `WM_CLIPBOARDUPDATE` handling: debounce (80 ms), retry while the clipboard is locked (6 attempts, up to 1.6 s), re-attach after sleep | done |
| `capture.py` | Raw snapshot → history item: kind (text / link / image), settings, size limit | done |
| `imaging.py` | DIB ↔ QImage (alpha aware), PNG, thumbnails | done |
| `store.py` | Encrypted SQLite store, dedup, limits, clear | done |
| `history.py` | Worker thread for conversion and storage; copy back to the clipboard | done |
| `ui/history_view.py` | List model, filtering + search, card delegate with buttons | done |
| `ui/detail_dialogs.py` | Text and image detail views | done |
| `ui/preview.py` | Preview desk: selected text as a page, image with a soft shadow, fit / 100% | done |
| `ui/main_window.py` | History window: action bar (Copy as primary), library pane, preview desk, status bar; menus with every command | done |
| `win32/input.py` | Paste mode: previous window, UIPI check, `SendInput` Ctrl+V | done |
| `win32/shortcut.py` | `.lnk` files via `IShellLinkW` (COM through ctypes); autostart shortcut in the Startup folder | done |
| `win32/processes.py` | Running programs with windows (for excluded applications) | done |
| `ui/settings_dialog.py` | Settings: General, History, Appearance, Privacy & security | done |
| `appearance.py` | Theme via `QStyleHints.setColorScheme` on the native windows11 style; Fusion only for dark mode on Windows 10 | done |

## Key decisions

### Clipboard monitoring
`AddClipboardFormatListener` on the hidden window delivers `WM_CLIPBOARDUPDATE` for every
clipboard change, no matter how it was made (keyboard, menu, program). No keyboard hooks
are used, so normal Copy/Paste is not affected.

Only a fixed set of formats is read: `CF_UNICODETEXT`, `HTML Format`, `Rich Text Format`,
`PNG`, `CF_DIBV5` / `CF_DIB`, `Csv`. Reading every format offered (Excel offers dozens with
delayed rendering) would be slow and could block the source application.

Content marked as not meant for history is skipped:
`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0`,
`Clipboard Viewer Ignore`.

The source application is resolved through `GetClipboardOwner` → process id → executable
name, and left empty when it cannot be identified reliably.

When the app itself writes to the clipboard, it adds a private marker format and remembers
the clipboard sequence number, so its own change is not recorded again (no loop, no
duplicates).

### Item rules
- If the clipboard has text, the item is a text item (or a link when the text is a single
  URL). HTML, RTF and CSV are kept with it when "Save formatted content" is on. A bitmap
  that comes with text (for example Excel cells) is not stored, because it is only a
  rendering of the text.
- Without text, an image is stored as PNG at its original resolution (the source PNG is
  kept as-is; DIB data is converted losslessly) together with a 128 px thumbnail.
- Duplicate detection uses an HMAC over all stored formats, so the same text with and
  without formatting are different items.
- Using an item again (copying it back) moves it to the top.
- Limits run after every new item and every hour: retention period, maximum item count
  and storage size; pinned items are never deleted automatically. If pinned items alone
  exceed the storage limit, the user is notified (at most once per hour).

### Storage and encryption
- SQLite (Python standard library) in WAL mode for crash safety.
- A random 256-bit data key is protected with DPAPI (`CryptProtectData`, current user
  scope) and stored next to the database. Item content is encrypted with AES-256-GCM using
  Windows CNG (`bcrypt.dll`) via ctypes, so no extra crypto library is needed.
- Only the current Windows user can decrypt the history.
- Metadata (preview text, source application, dimensions), every format and the thumbnail
  are encrypted; each blob is bound to its item and field through the GCM associated data.
- `secure_delete` and incremental vacuum are on, so deleted content does not stay in the
  file.
- If the store cannot be opened or decrypted (for example the key file is missing), the
  old files are renamed to `*.broken-<timestamp>` and a new, empty history is started.
- Search works on an in-memory index of the decrypted text (up to 200,000 characters
  per item), built on a worker thread at start-up and kept up to date; until it is ready,
  the preview is searched.

### Paste mode
When the history opens, the app remembers the active top-level window (ignoring its own
windows, the taskbar and the desktop). On paste it writes the item to the clipboard,
hides its window, brings the remembered window back to the foreground and sends Ctrl+V
with `SendInput` (modifier keys still held from the hotkey are released first). If the
target runs elevated while the app does not (UIPI blocks input), or the target cannot be
activated, the content stays on the clipboard and the user is told to paste manually.

### Reliability
| Situation | Handling |
|---|---|
| Clipboard locked by another program | Reading is retried 6 times (50 ms to 1.6 s, not blocking the UI); writing is retried 10 times (20 ms). |
| Very fast changes | Updates are debounced (80 ms); only the latest content is read. Not every value can be guaranteed. |
| Sleep / hibernate | On `WM_POWERBROADCAST` resume the listener is re-attached and the clipboard is checked. |
| Unexpected termination | SQLite in WAL mode; committed items survive (tested by killing a process mid-session). |
| Damaged or undecryptable store | Files are renamed to `*.broken-<timestamp>`, a new store starts, the user is notified. |
| Errors in single operations | Logged; monitoring and processing continue. Unhandled exceptions show a dialog that points to the log. |
| Unsupported formats | Ignored. |
| Many items | Item metadata is decrypted once and cached; the list is reloaded only when the window is visible. 10,000 items: list load about 0.2 s cold, search about 10 ms. |
| Multiple monitors / DPI | The window opens centred on the monitor with the mouse cursor; Qt handles per-monitor DPI. |
| Second start | The running instance opens its window; the second process exits. |

### First launch
Until the user confirms the welcome screen, the clipboard listener is not attached, so
nothing is recorded. Exit on that screen quits without changing any settings.

### Global hotkey
`RegisterHotKey` on the hidden window; default `Ctrl+Alt+V`. If registration fails, the
user is told the shortcut is taken and can pick another one in Settings. While the
Settings dialog is open the hotkey is unregistered so it can be typed into the editor.

### Single instance
A named mutex in the `Local\` namespace (per session). A second start finds the running
instance's hidden window by title, grants it foreground rights and posts a registered
message that opens the history window.

### DPI
Qt 6 makes the process per-monitor DPI aware (v2) at start-up.

### Files
| Path | Content |
|---|---|
| `%LOCALAPPDATA%\DCXI ClipboardManager\settings.json` | Settings |
| `%LOCALAPPDATA%\DCXI ClipboardManager\logs\` | Rotating log |
| `%LOCALAPPDATA%\DCXI ClipboardManager\data\` | History database (default location) |

The data folder can be changed in Settings; the files are moved on the worker thread while
nothing else uses the store, and moved back if anything fails. "Remove all app data"
deletes the store files, the settings, the logs and the autostart shortcut.

No registry writes, no services, no network access.

Renamed in 0.1.6 (from "Clipboard Manager"): at start-up the old folder
`%LOCALAPPDATA%\Clipboard Manager` is renamed to the new one, and an old autostart
shortcut `Clipboard Manager.lnk` is replaced by one with the new name. Internal
identifiers (single-instance mutex, window messages, clipboard marker format, DPAPI key
entropy) keep the name `ClipboardManager`, so the existing encrypted history stays
readable.

The formatted text view (`QTextBrowser`) loads no resources: images, links and file
references inside the HTML are ignored.

### Autostart
Optional and only when the user enables it: a shortcut `DCXI ClipboardManager.lnk` in the
user's Startup folder (`FOLDERID_Startup`). Because every version has its own EXE name,
the app updates an existing shortcut to the running EXE at start-up.

### Packaging
PyInstaller spec `app/packaging/clipboard_manager.spec`, windowed, `upx=False`,
manifest `asInvoker`, version resource generated from `__version__`. Unused Qt modules,
plugins, translations and `opengl32sw.dll` are excluded. `CM_ONEFILE=1` selects the
single-EXE variant.

Note: the single EXE unpacks itself to `%TEMP%\_MEI*` at start-up. Where AppLocker/WDAC
blocks DLLs from `%TEMP%`, use the portable ZIP variant from an allowed location.
