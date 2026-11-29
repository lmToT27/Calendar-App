import json

import pytest

from cal.core.settings import Settings, load_settings, save_settings


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    value = Settings(start_view="week", close_to_background=False)
    save_settings(path, value)
    loaded, errors = load_settings(path)
    assert loaded == value
    assert errors == []


def test_bad_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"start_view":"bad"}', encoding="utf-8")
    loaded, errors = load_settings(path)
    assert loaded == Settings()
    assert errors


def test_unknown_settings_are_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"appearance": "light", "future": 1}))
    loaded, errors = load_settings(path)
    assert loaded.appearance == "light"
    assert "future" in errors[0]


def test_settings_validation():
    with pytest.raises(ValueError):
        Settings(reminder_poll_seconds=1)
