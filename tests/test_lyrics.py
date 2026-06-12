from spotlyrics.lyrics import LyricsService, parse_lrc, track_key
from spotlyrics.models import LyricsDownloadStatus, LyricsLine, LyricsResult, TrackInfo
from spotlyrics.settings import SettingsStore


def test_parse_lrc_supports_multiple_timestamps_and_offset():
    content = """
[ar:Artist]
[offset:100]
[00:01.20][00:02.300]Hello
[01:03]World
"""
    lines = parse_lrc(content)
    assert [(line.time_ms, line.text) for line in lines] == [
        (1300, "Hello"),
        (2400, "Hello"),
        (63100, "World"),
    ]


def test_track_key_is_stable_for_whitespace_and_case():
    first = TrackInfo(" Song ", "ARTIST", duration_ms=180400)
    second = TrackInfo("song", "artist", duration_ms=180000)
    assert track_key(first) == track_key(second)


def test_download_skips_cached_lyrics(tmp_path):
    service = LyricsService(SettingsStore(tmp_path))
    track = TrackInfo("Song", "Artist", duration_ms=180000)
    service.cache_dir.mkdir()
    (service.cache_dir / f"{track_key(track)}.lrc").write_text("[00:01]Hello", encoding="utf-8")
    assert service.download(track).status == LyricsDownloadStatus.CACHED


def test_download_writes_successful_lrclib_result(tmp_path, monkeypatch):
    service = LyricsService(SettingsStore(tmp_path))
    track = TrackInfo("Song", "Artist", duration_ms=180000)
    monkeypatch.setattr(
        service,
        "_fetch",
        lambda selected, raise_errors=False: LyricsResult((LyricsLine(1000, "Hello"),), "lrclib"),
    )
    result = service.download(track)
    assert result.status == LyricsDownloadStatus.DOWNLOADED
    assert service.is_cached(track)
