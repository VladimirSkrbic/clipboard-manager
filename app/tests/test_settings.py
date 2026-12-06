import json

from clipboard_manager.settings import Settings, load_settings, save_settings, settings_from_dict


def test_missing_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path / "settings.json") == Settings()


def test_corrupt_file_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_settings(path) == Settings()


def test_non_object_gives_defaults():
    assert settings_from_dict([1, 2, 3]) == Settings()


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(max_items=1000, theme="dark", excluded_apps=["keepass.exe"])
    save_settings(path, settings)
    assert load_settings(path) == settings


def test_invalid_values_fall_back_per_field():
    raw = {
        "max_items": 7,
        "theme": "purple",
        "start_minimized": "yes",
        "max_storage_mb": 5,
        "max_item_size_mb": True,
        "retention": "7d",
        "global_hotkey": "Shift+V",
        "excluded_apps": ["ok.exe", ""],
        "density": "compact",
        "unknown_key": 1,
    }
    settings = settings_from_dict(raw)
    defaults = Settings()
    assert settings.max_items == defaults.max_items
    assert settings.theme == defaults.theme
    assert settings.start_minimized == defaults.start_minimized
    assert settings.max_storage_mb == defaults.max_storage_mb
    assert settings.max_item_size_mb == defaults.max_item_size_mb
    assert settings.global_hotkey == defaults.global_hotkey
    assert settings.excluded_apps == []
    assert settings.retention == "7d"
    assert settings.density == "compact"


def test_unlimited_items_allowed():
    assert settings_from_dict({"max_items": 0}).max_items == 0


def test_save_writes_json(tmp_path):
    path = tmp_path / "sub" / "settings.json"
    save_settings(path, Settings())
    assert json.loads(path.read_text(encoding="utf-8"))["global_hotkey"] == "Ctrl+Alt+V"
