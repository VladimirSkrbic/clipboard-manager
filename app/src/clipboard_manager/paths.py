"""Locations of the app's files in the current user's local profile."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from clipboard_manager import APP_NAME


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @classmethod
    def default(cls) -> AppPaths:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return cls(Path(base) / APP_NAME)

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
