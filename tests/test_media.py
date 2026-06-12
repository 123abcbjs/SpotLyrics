from spotlyrics.media import MediaSessionService, _playback_state
from spotlyrics.models import PlaybackSnapshot, PlaybackState, TrackInfo


def test_media_service_can_stop_before_start():
    MediaSessionService().stop()


def test_winrt_numeric_playback_status_is_mapped_correctly():
    assert _playback_state(4) == PlaybackState.PLAYING
    assert _playback_state(5) == PlaybackState.PAUSED
    assert _playback_state(3) == PlaybackState.STOPPED


def test_repeated_spotify_position_keeps_original_clock_anchor():
    track = TrackInfo("Song", "Artist", duration_ms=100_000)
    previous = PlaybackSnapshot(track, 10_000, PlaybackState.PLAYING, 5.0, True)
    repeated = PlaybackSnapshot(track, 10_000, PlaybackState.PLAYING, 5.5, True)
    assert MediaSessionService._stabilize_snapshot(previous, repeated) is previous


def test_real_timeline_or_state_change_reanchors_snapshot():
    track = TrackInfo("Song", "Artist", duration_ms=100_000)
    previous = PlaybackSnapshot(track, 10_000, PlaybackState.PLAYING, 5.0, True)
    advanced = PlaybackSnapshot(track, 14_500, PlaybackState.PLAYING, 9.5, True)
    paused = PlaybackSnapshot(track, 10_000, PlaybackState.PAUSED, 5.5, True)
    assert MediaSessionService._stabilize_snapshot(previous, advanced) is advanced
    assert MediaSessionService._stabilize_snapshot(previous, paused) is paused
