# IT approval request – DCXI ClipboardManager

## Purpose
DCXI ClipboardManager keeps a local history of copied text, formatted text and images so that
users can find and reuse earlier clipboard content.

## Technical profile
| Item | Value |
|---|---|
| Distribution | Single portable EXE (`DCXI-ClipboardManager-<version>.exe`); alternative portable ZIP |
| Installation | None; no installer, no MSI |
| Privileges | Standard user; manifest `asInvoker`; no UAC prompt |
| Services / drivers | None |
| Registry | No writes |
| Network | None; the app does not open network connections |
| Autostart | Optional; only a shortcut in the user's `shell:startup` folder, created with the user's consent |
| Files written | `%LOCALAPPDATA%\DCXI ClipboardManager\` (settings, logs, encrypted history) |
| Runtime | Bundled (Python 3.13, Qt 6); nothing to install |
| Single EXE behaviour | Unpacks its libraries to `%TEMP%\_MEI*` at start and removes them on exit |
| Windows APIs used | Clipboard format listener, `RegisterHotKey`, named mutex, `SendInput` (paste into the previous window on user request), DPAPI and CNG for encryption |

## Data protection
- Clipboard content can contain confidential data (passwords, tokens, personal data).
- History is stored only on the local computer, encrypted with AES-256-GCM. The key is
  protected with Windows DPAPI for the current user, so other users cannot read it.
- Content marked by applications as not meant for clipboard history (for example by
  password managers) is not recorded.
- Monitoring can be paused at any time, and applications can be excluded.
- Clipboard content is never written to log files and never sent anywhere.
- Users can delete the history at any time; on removal, deleting the app folder removes
  all data.
- The app cannot guarantee to recognise all confidential content automatically.

## Third-party components
Qt for Python / Qt 6 (LGPL-3.0, dynamically linked, unmodified), Python (PSF-2.0),
PyInstaller bootloader (GPL with distribution exception). See `THIRD-PARTY-NOTICES.md`.

## Request
Approval to run the EXE on company computers under AppLocker/WDAC policy (hash or path
rule). If DLL rules block files in `%TEMP%`, the portable ZIP variant can be approved for
a fixed path instead.
