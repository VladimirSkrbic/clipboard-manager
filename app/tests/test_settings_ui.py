from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from clipboard_manager.actions import AppActions
from clipboard_manager.appearance import apply_theme
from clipboard_manager.capture import CapturedItem
from clipboard_manager.history import HistoryService
from clipboard_manager.settings import Settings
from clipboard_manager.store import DB_NAME, KEY_NAME
from clipboard_manager.ui.main_window import MainWindow
from clipboard_manager.ui.settings_dialog import (
    SettingsContext,
    SettingsDialog,
    limits_are_stricter,
)
from clipboard_manager.win32.shortcut import Autostart, create_shortcut, read_shortcut


def context(**overrides):
    values = dict(
        autostart_enabled=False,
        default_data_dir=Path("C:/data"),
        usage=lambda: (3, 2048),
        clear_history=lambda include_pinned: 2,
        remove_all_data=lambda: None,
        running_apps=lambda: ["notepad.exe"],
    )
    values.update(overrides)
    return SettingsContext(**values)


@pytest.mark.parametrize(
    "old,new,stricter",
    [
        (Settings(max_items=500), Settings(max_items=100), True),
        (Settings(max_items=100), Settings(max_items=500), False),
        (Settings(max_items=0), Settings(max_items=1000), True),
        (Settings(max_items=1000), Settings(max_items=0), False),
        (Settings(max_storage_mb=500), Settings(max_storage_mb=100), True),
        (Settings(retention="30d"), Settings(retention="7d"), True),
        (Settings(retention="never"), Settings(retention="90d"), True),
        (Settings(retention="7d"), Settings(retention="never"), False),
        (Settings(), Settings(), False),
    ],
)
def test_limits_are_stricter(old, new, stricter):
    assert limits_are_stricter(old, new) is stricter


def test_dialog_shows_and_returns_values(qtbot):
    original = Settings(max_items=250, theme="dark", excluded_apps=["keepass.exe"])
    dialog = SettingsDialog(original, context(autostart_enabled=True))
    qtbot.addWidget(dialog)
    assert dialog.tabs.count() == 4
    assert [dialog.tabs.tabText(i) for i in range(4)] == [
        "General",
        "History",
        "Appearance",
        "Privacy && security",
    ]
    assert dialog.autostart_requested()
    assert "3 item(s), 2.0 KB" in dialog.usage_label.text()
    # Unchanged dialog returns equal settings
    assert dialog.result_settings() == original

    dialog.max_items.setCurrentIndex(dialog.max_items.findData(0))
    dialog.save_images.setChecked(False)
    dialog.paused.setChecked(True)
    dialog.default_action.setCurrentIndex(dialog.default_action.findData("paste"))
    for button in dialog.density_group.buttons():
        if button.property("value") == "compact":
            button.setChecked(True)
    dialog.excluded.addItem("chrome.exe")
    result = dialog.result_settings()
    assert result.max_items == 0
    assert not result.save_images
    assert result.monitoring_paused
    assert result.default_action == "paste"
    assert result.density == "compact"
    assert result.excluded_apps == ["keepass.exe", "chrome.exe"]
    assert original.max_items == 250  # the original is not modified


def test_default_location_is_stored_as_empty(qtbot):
    dialog = SettingsDialog(Settings(data_location="D:/x"), context())
    qtbot.addWidget(dialog)
    assert dialog.result_settings().data_location == "D:/x"
    dialog._set_location("C:/data")
    assert dialog.result_settings().data_location == ""
    assert "(default)" in dialog.location.text()


def test_theme_switch(qapp):
    if qapp.platformName() == "offscreen":
        pytest.skip("The offscreen platform has no color scheme support")
    apply_theme(qapp, "dark")
    assert qapp.styleHints().colorScheme() == Qt.ColorScheme.Dark
    apply_theme(qapp, "light")
    assert qapp.styleHints().colorScheme() == Qt.ColorScheme.Light
    apply_theme(qapp, "system")


def test_minimize_to_tray_hides_window(qtbot):
    window = MainWindow(AppActions())
    qtbot.addWidget(window)
    window.minimize_to_tray = True
    window.show()
    qtbot.waitExposed(window)
    window.showMinimized()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=2000)


def test_shortcut_round_trip(tmp_path):
    link = tmp_path / "test.lnk"
    create_shortcut(link, r"C:\Windows\notepad.exe", "--flag", r"C:\Windows", "Test")
    assert read_shortcut(link) == (r"C:\Windows\notepad.exe", "--flag")


def test_autostart_enable_refresh_disable(tmp_path):
    autostart = Autostart(tmp_path)
    assert not autostart.is_enabled()
    autostart.refresh()  # nothing to refresh
    assert not autostart.is_enabled()
    autostart.enable()
    assert autostart.is_enabled()
    create_shortcut(autostart.path, r"C:\old\ClipboardManager-0.0.1.exe")
    autostart.refresh()  # points to the running program again
    assert "ClipboardManager-0.0.1" not in read_shortcut(autostart.path)[0]
    autostart.disable()
    assert not autostart.is_enabled()


def _service(path):
    service, _ = HistoryService.open(path, Settings())
    service.store.add(CapturedItem(kind="text", formats={"text": b"moved"}, preview="moved"), now=1)
    return service


def test_relocate_moves_history(tmp_path):
    service = _service(tmp_path / "a")
    try:
        service.relocate(tmp_path / "b")
        assert [i.preview for i in service.items()] == ["moved"]
        assert (tmp_path / "b" / DB_NAME).exists()
        assert not (tmp_path / "a" / DB_NAME).exists()
    finally:
        service.shutdown()


def test_relocate_refuses_folder_with_history(tmp_path):
    other = _service(tmp_path / "b")
    other.shutdown()
    service = _service(tmp_path / "a")
    try:
        with pytest.raises(OSError):
            service.relocate(tmp_path / "b")
        assert [i.preview for i in service.items()] == ["moved"]  # still usable
        assert (tmp_path / "a" / DB_NAME).exists()
    finally:
        service.shutdown()


def test_delete_all_data(tmp_path):
    service = _service(tmp_path / "a")
    service.delete_all_data()
    service.shutdown()
    assert not (tmp_path / "a" / DB_NAME).exists()
    assert not (tmp_path / "a" / KEY_NAME).exists()


def test_autostart_shortcut_from_before_the_rename_is_replaced(tmp_path):
    autostart = Autostart(tmp_path)
    create_shortcut(autostart.legacy_path, r"C:\old\ClipboardManager-0.1.5.exe")
    autostart.refresh()
    assert not autostart.legacy_path.exists()
    assert autostart.is_enabled()
    assert autostart.path.name == "DCXI ClipboardManager.lnk"
    autostart.disable()
    assert not autostart.is_enabled()
