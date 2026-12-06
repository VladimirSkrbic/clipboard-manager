"""Global hotkey: parsing of shortcut text and registration with RegisterHotKey."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from clipboard_manager.win32 import api

log = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIERS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
}
_MODIFIER_ORDER = ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win"))

_NAMED_KEYS = {
    "space": (0x20, "Space"),
    "pgup": (0x21, "PgUp"),
    "pageup": (0x21, "PgUp"),
    "pgdown": (0x22, "PgDown"),
    "pagedown": (0x22, "PgDown"),
    "end": (0x23, "End"),
    "home": (0x24, "Home"),
    "ins": (0x2D, "Ins"),
    "insert": (0x2D, "Ins"),
    "del": (0x2E, "Del"),
    "delete": (0x2E, "Del"),
}


@dataclass(frozen=True)
class Hotkey:
    modifiers: int
    vk: int
    text: str


def _parse_key(token: str) -> tuple[int, str]:
    upper = token.upper()
    if len(upper) == 1 and ("A" <= upper <= "Z" or "0" <= upper <= "9"):
        return ord(upper), upper
    if upper.startswith("F") and upper[1:].isdigit() and 1 <= int(upper[1:]) <= 24:
        return 0x70 + int(upper[1:]) - 1, upper
    named = _NAMED_KEYS.get(token.lower())
    if named:
        return named
    raise ValueError(f"Unsupported key: {token!r}")


def parse_hotkey(text: str) -> Hotkey:
    """Parse text like 'Ctrl+Alt+V' (as produced by QKeySequence portable text)."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty shortcut")
    tokens = [t.strip() for t in text.split("+")]
    if any(not t for t in tokens):
        raise ValueError(f"Invalid shortcut: {text!r}")
    *mod_tokens, key_token = tokens
    modifiers = 0
    for token in mod_tokens:
        flag = _MODIFIERS.get(token.lower())
        if flag is None:
            raise ValueError(f"Unknown modifier: {token!r}")
        modifiers |= flag
    if not modifiers & (MOD_CONTROL | MOD_ALT | MOD_WIN):
        raise ValueError("Shortcut needs Ctrl, Alt or Win")
    vk, key_text = _parse_key(key_token)
    names = [name for flag, name in _MODIFIER_ORDER if modifiers & flag]
    return Hotkey(modifiers, vk, "+".join([*names, key_text]))


class HotkeyRegistration:
    """One global hotkey bound to a window; WM_HOTKEY arrives with wParam == HOTKEY_ID."""

    HOTKEY_ID = 1

    def __init__(self, hwnd: int) -> None:
        self._hwnd = hwnd
        self.current: Hotkey | None = None

    def register(self, hotkey: Hotkey) -> bool:
        self.unregister()
        ok = api.user32.RegisterHotKey(
            self._hwnd, self.HOTKEY_ID, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk
        )
        if not ok:
            log.warning("RegisterHotKey failed for %s (error %s)", hotkey.text, api.last_error())
            return False
        self.current = hotkey
        log.info("Global hotkey registered: %s", hotkey.text)
        return True

    def unregister(self) -> None:
        if self.current is not None:
            api.user32.UnregisterHotKey(self._hwnd, self.HOTKEY_ID)
            self.current = None
