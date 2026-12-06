import pytest

from clipboard_manager.win32.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    parse_hotkey,
)


def test_default_hotkey():
    hk = parse_hotkey("Ctrl+Alt+V")
    assert hk.modifiers == MOD_CONTROL | MOD_ALT
    assert hk.vk == ord("V")
    assert hk.text == "Ctrl+Alt+V"


def test_normalises_order_and_case():
    hk = parse_hotkey("shift+meta+ctrl+f5")
    assert hk.modifiers == MOD_CONTROL | MOD_SHIFT | MOD_WIN
    assert hk.vk == 0x74
    assert hk.text == "Ctrl+Shift+Win+F5"


def test_digit_and_named_keys():
    assert parse_hotkey("Alt+1").vk == ord("1")
    assert parse_hotkey("Ctrl+Space").vk == 0x20
    assert parse_hotkey("Ctrl+PgDown").text == "Ctrl+PgDown"


@pytest.mark.parametrize("text", ["", "V", "Shift+V", "Ctrl+", "Ctrl+Foo", "Hyper+V", "Ctrl+F25"])
def test_invalid(text):
    with pytest.raises(ValueError):
        parse_hotkey(text)
