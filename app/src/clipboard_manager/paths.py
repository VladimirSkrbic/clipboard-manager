"""Locations of the app's files in the current user's local profile."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from clipboard_manager import APP_NAME, LEGACY_APP_NAME


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @classmethod
    def default(cls) -> AppPaths:
        base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
        return cls(migrate_legacy_root(base / LEGACY_APP_NAME, base / APP_NAME))

    @property
    def settings_file(self) -> Path:
        return self.root / "settings.json"

    @property
    def log_dir(self) -> Path:
        return self.root / "logs"

    @property
    def log_file(self) -> Path:
        return self.log_dir / "clipboard-manager.log"

    @property
    def default_data_dir(self) -> Path:
        return self.root / "data"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)


def migrate_legacy_root(legacy: Path, root: Path) -> Path:
    """Move the files of a version before the rename to the new folder. If the folder
    cannot be moved (e.g. an old version is still running), the old one is used."""
    if root.exists() or not legacy.is_dir():
        return root
    try:
        legacy.rename(root)
    except OSError:
        return legacy
    return root
