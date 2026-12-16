# DCXI ClipboardManager

A portable Windows 10/11 tray app that keeps a local, encrypted history of everything you
copy (text, formatted text, images) and lets you find and reuse it. No installation, no
admin rights, no network access.

- Functional specification: [clipboard-manager-spec.md](clipboard-manager-spec.md)
- User guide: [docs/user-guide.md](docs/user-guide.md)
- Architecture: [docs/architecture.md](docs/architecture.md)
- IT approval request: [docs/it-approval-request.md](docs/it-approval-request.md)
- Third-party notices: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)

## Repository layout

| Path | Content |
|---|---|
| `app/src/clipboard_manager` | Application code |
| `app/tests` | pytest / pytest-qt tests |
| `app/packaging` | PyInstaller spec, icon generator, `build.ps1` |
| `docs/` | User guide, architecture, IT approval request |
| `release/` | Build output (not in Git) |

## Development setup

Requirements: Python 3.13 (64-bit). The venv and all build intermediates are kept
**outside OneDrive**:

```powershell
python -m venv "$env:USERPROFILE\dev\clipboard-manager-venv"
& "$env:USERPROFILE\dev\clipboard-manager-venv\Scripts\python.exe" -m pip install -r app\requirements-dev.txt
```

Run from source:

```powershell
cd app
& "$env:USERPROFILE\dev\clipboard-manager-venv\Scripts\python.exe" -m clipboard_manager
```

(`PYTHONPATH` must include `app\src`, e.g. `$env:PYTHONPATH = "src"`.)

Lint and tests:

```powershell
cd app
& "$env:USERPROFILE\dev\clipboard-manager-venv\Scripts\python.exe" -m ruff check .
& "$env:USERPROFILE\dev\clipboard-manager-venv\Scripts\python.exe" -m pytest
```

## Build

1. Bump `__version__` in `app/src/clipboard_manager/__init__.py` (patch number).
2. Run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File app\packaging\build.ps1
   ```

The script runs lint, tests, generates the icon, builds with PyInstaller and writes:

- `release/DCXI-ClipboardManager-<version>.exe` (single EXE)
- `release/DCXI-ClipboardManager-<version>-portable.zip` (onedir variant)

Build intermediates go to `%USERPROFILE%\dev\clipboard-manager-build` and are deleted at
the end. Only the newest 3 releases are kept in `release/`.

Before starting a new build for testing, close the running app (tray > Exit).

## Maintenance notes

- **Versioning:** bump the patch number in `__init__.py` for every build that is handed
  over for testing; a running EXE is locked and each version gets its own file name.
- **Logs:** `%LOCALAPPDATA%\DCXI ClipboardManager\logs` (rotating, 5 x 1 MB). Never log
  clipboard content.
- **Store schema:** `SCHEMA_VERSION` in `store.py`. A schema change needs a migration
  step in `HistoryStore._open`.
- **Clipboard formats:** the formats that are read are listed in `win32/clipboard.py`;
  how they become items is decided in `capture.py`.
- **Tests:** `app/tests/test_clipboard.py` uses the real Windows clipboard (the text on
  the clipboard is restored afterwards). All other tests run with the offscreen Qt
  platform.
- **Dependencies:** pinned in `app/requirements*.txt`. After an upgrade run the full
  build and check `THIRD-PARTY-NOTICES.md`.
