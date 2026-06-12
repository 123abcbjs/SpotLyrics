from spotlyrics.models import LyricsLine, PlaybackSnapshot, PlaybackState, TrackInfo
from spotlyrics.synchronizer import PlaybackSynchronizer


def test_interpolates_position_only_while_playing():
    sync = PlaybackSynchronizer()
    track = TrackInfo("Song", "Artist", duration_ms=10_000)
    playing = PlaybackSnapshot(track, 1000, PlaybackState.PLAYING, 5.0, True)
    paused = PlaybackSnapshot(track, 1000, PlaybackState.PAUSED, 5.0, True)
    assert sync.position_ms(playing, now=6.5) == 2500
    assert sync.position_ms(paused, now=6.5) == 1000


def test_applies_and_clamps_global_lyrics_offset():
    sync = PlaybackSynchronizer()
    track = TrackInfo("Song", "Artist", duration_ms=10_000)
    snapshot = PlaybackSnapshot(track, 1000, PlaybackState.PAUSED, 5.0, True)
    assert sync.position_ms(snapshot, offset_ms=250) == 1250
    assert sync.position_ms(snapshot, offset_ms=-2000) == 0
    assert sync.position_ms(snapshot, offset_ms=20_000) == 10_000


def test_selects_current_and_next_lines():
    sync = PlaybackSynchronizer()
    lines = (LyricsLine(1000, "one"), LyricsLine(2000, "two"))
    assert sync.current_and_next(lines, 500) == ("", "one")
    assert sync.current_and_next(lines, 1500) == ("one", "two")
    assert sync.current_and_next(lines, 2500) == ("two", "")
    assert sync.current_index(lines, 500) == -1
    assert sync.current_index(lines, 1500) == 0
    assert sync.current_index(lines, 2500) == 1
