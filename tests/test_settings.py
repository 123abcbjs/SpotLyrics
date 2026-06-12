import json

from spotlyrics.settings import SettingsStore


def test_settings_are_persisted(tmp_path):
    settings = SettingsStore(tmp_path)
    settings.update(
        {
            "overlay_x": 42,
            "overlay_locked": True,
            "color_theme": "cyan",
            "font_size": "large",
            "font_family": "georgia",
            "font_bold": False,
            "font_italic": True,
            "outline_color": "purple",
            "outline_width": 7,
            "overlay_width": 1000,
            "overlay_line_count": 1,
            "show_translations": False,
            "translation_source": "agent",
            "startup_enabled": True,
            "lyrics_offset_ms": 750,
        }
    )
    restored = SettingsStore(tmp_path)
    assert restored.get("overlay_x") == 42
    assert restored.get("overlay_locked") is True
    assert restored.get("color_theme") == "cyan"
    assert restored.get("font_size") == "large"
    assert restored.get("font_family") == "georgia"
    assert restored.get("font_bold") is False
    assert restored.get("font_italic") is True
    assert restored.get("outline_color") == "purple"
    assert restored.get("outline_width") == 7
    assert restored.get("overlay_width") == 1000
    assert restored.get("overlay_line_count") == 1
    assert restored.get("show_translations") is False
    assert restored.get("translation_source") == "agent"
    assert restored.get("startup_enabled") is True
    assert restored.get("lyrics_offset_ms") == 750
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["overlay_x"] == 42
