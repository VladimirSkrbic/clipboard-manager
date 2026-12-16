"""User settings stored as JSON and validated on load (bad values fall back to defaults)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_HOTKEY = "Ctrl+Alt+V"

MAX_ITEMS_CHOICES = (25, 50, 100, 250, 500, 1000, 0)  # 0 = unlimited
RETENTION_CHOICES = ("24h", "7d", "30d", "90d", "never")
DEFAULT_ACTION_CHOICES = ("copy", "paste")
THEME_CHOICES = ("system", "light", "dark")
DENSITY_CHOICES = ("compact", "comfortable")
TEXT_VIEW_CHOICES = ("formatted", "plain")  # how formatted text is shown in the details

MAX_STORAGE_MB_RANGE = (10, 100_000)
MAX_ITEM_SIZE_MB_RANGE = (1, 1_000)


@dataclass
class Settings:
    # General
    start_minimized: bool = True
    minimize_to_tray: bool = True
    close_after_select: bool = True
    default_action: str = "copy"
    global_hotkey: str = DEFAULT_HOTKEY
    # History
    max_items: int = 500
    max_storage_mb: int = 500
    max_item_size_mb: int = 20
    retention: str = "30d"
    remove_duplicates: bool = True
    save_text: bool = True
    save_images: bool = True
    save_formatted: bool = True
    # Appearance
    theme: str = "system"
    density: str = "comfortable"
    text_view: str = "formatted"
    # Privacy & Security
    monitoring_paused: bool = False
    excluded_apps: list[str] = field(default_factory=list)
    data_location: str = ""  # empty = default location in the local profile
    # State
    first_launch_done: bool = False


def _is_valid(name: str, value: Any) -> bool:
    if name in {
        "start_minimized",
        "minimize_to_tray",
        "close_after_select",
        "remove_duplicates",
        "save_text",
        "save_images",
        "save_formatted",
        "monitoring_paused",
        "first_launch_done",
    }:
        return isinstance(value, bool)
    if name == "default_action":
        return value in DEFAULT_ACTION_CHOICES
    if name == "global_hotkey":
        from clipboard_manager.win32.hotkey import parse_hotkey

        try:
            parse_hotkey(value)
        except (ValueError, TypeError):
            return False
        return True
    if name == "max_items":
        return type(value) is int and value in MAX_ITEMS_CHOICES
    if name == "max_storage_mb":
        return type(value) is int and MAX_STORAGE_MB_RANGE[0] <= value <= MAX_STORAGE_MB_RANGE[1]
    if name == "max_item_size_mb":
        return (
            type(value) is int and MAX_ITEM_SIZE_MB_RANGE[0] <= value <= MAX_ITEM_SIZE_MB_RANGE[1]
        )
    if name == "retention":
        return value in RETENTION_CHOICES
    if name == "theme":
        return value in THEME_CHOICES
    if name == "density":
        return value in DENSITY_CHOICES
    if name == "text_view":
        return value in TEXT_VIEW_CHOICES
    if name == "excluded_apps":
        return isinstance(value, list) and all(isinstance(v, str) and v for v in value)
    if name == "data_location":
        return isinstance(value, str)
    return False


def settings_from_dict(raw: Any) -> Settings:
    """Build settings from untrusted data, keeping defaults for missing or invalid values."""
    settings = Settings()
    if not isinstance(raw, dict):
        return settings
    for f in fields(Settings):
        if f.name not in raw:
            continue
        value = raw[f.name]
        if _is_valid(f.name, value):
            setattr(settings, f.name, value)
        else:
            log.warning("Invalid value for setting '%s', using default", f.name)
    return settings


def load_settings(path: Path) -> Settings:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError):
        log.warning("Settings file could not be read, using defaults", exc_info=True)
        return Settings()
    return settings_from_dict(raw)


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    os.replace(tmp, path)
