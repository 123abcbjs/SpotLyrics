import json

from spotlyrics.models import LyricsLine, TrackInfo
from spotlyrics.settings import SettingsStore
from spotlyrics.translations import TranslationService


def test_translations_are_saved_per_timestamp_and_track(tmp_path):
    service = TranslationService(SettingsStore(tmp_path))
    track = TrackInfo("Song", "Artist", duration_ms=100_000)
    lines = (LyricsLine(1000, "Hello"), LyricsLine(2000, "World"))
    service.save(track, lines, {1000: "你好", 2000: "", 9999: "invalid"})
    assert service.load(track) == {1000: "你好"}

    files = list((tmp_path / "translations").glob("*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text(encoding="utf-8")) == {"1000": "你好"}


def test_missing_or_invalid_translation_file_returns_empty(tmp_path):
    service = TranslationService(SettingsStore(tmp_path))
    track = TrackInfo("Song", "Artist", duration_ms=100_000)
    assert service.load(track) == {}
    service.directory.mkdir()
    service._path(track).write_text("invalid", encoding="utf-8")
    assert service.load(track) == {}


def test_translation_status_tracks_partial_complete_and_agent_sources(tmp_path):
    settings = SettingsStore(tmp_path)
    service = TranslationService(settings)
    track = TrackInfo("Song", "Artist", "", 120000)
    lines = (LyricsLine(1000, "Hello"), LyricsLine(2000, "World"))
    assert service.status(track, lines) == "无翻译"
    service.save(track, lines, {1000: "你好"})
    assert service.status(track, lines) == "部分翻译"
    service.save(track, lines, {1000: "你好", 2000: "世界"})
    assert service.status(track, lines) == "可用翻译"
    service.save(track, lines, {1000: "Agent 你好", 2000: "Agent 世界"}, "agent")
    assert service.load(track, "agent")[2000] == "Agent 世界"
    assert service.available_sources(track) == (True, True)


def test_agent_translation_metadata_and_chinese_lines_are_supported(tmp_path):
    service = TranslationService(SettingsStore(tmp_path))
    track = TrackInfo("Song", "Artist", "", 120000)
    lines = (LyricsLine(1000, "Hello"), LyricsLine(2000, "中文歌词"))
    service.save(track, lines, {1000: "你好"}, "agent", "builtin-poetic", "诗意译者")
    assert service.load(track, "agent") == {1000: "你好"}
    assert service.status(track, lines) == "可用翻译"
    payload = json.loads(service._path(track, "agent").read_text(encoding="utf-8"))
    assert payload["agent_name"] == "诗意译者"
    assert service.agent_metadata(track) == ("builtin-poetic", "诗意译者")
