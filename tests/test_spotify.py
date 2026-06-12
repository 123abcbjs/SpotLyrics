from spotlyrics.models import LibraryGroup, LibraryTrack
from spotlyrics.settings import SettingsStore
from spotlyrics.spotify import (
    SpotifyAuthService,
    SpotifyLibraryService,
    dpapi_protect,
    dpapi_unprotect,
)


class FakeAuth:
    def access_token(self):
        return "token"


def test_dpapi_round_trip():
    value = b"refresh-token"
    encrypted = dpapi_protect(value)
    assert dpapi_unprotect(encrypted) == value
    assert encrypted != value


def test_library_cache_round_trip(tmp_path):
    settings = SettingsStore(tmp_path)
    service = SpotifyLibraryService(FakeAuth(), settings)
    groups = (
        LibraryGroup(
            "liked",
            "喜欢的歌曲",
            "liked",
            (LibraryTrack("1", "Song", "Artist", "Album", 123000),),
        ),
    )
    service._save_cache(groups)
    assert service.load_cache() == groups


def test_spotify_pagination_follows_next_url(tmp_path, monkeypatch):
    service = SpotifyLibraryService(FakeAuth(), SettingsStore(tmp_path))
    pages = {
        "https://api.spotify.com/v1/me/tracks?limit=50": {
            "items": [{"track": {"id": "1"}}],
            "next": "page-2",
        },
        "page-2": {"items": [{"track": {"id": "2"}}], "next": None},
    }
    monkeypatch.setattr(service, "_request", pages.__getitem__)
    assert len(service._paginate("/me/tracks")) == 2


def test_library_refresh_reads_current_playlist_item_field(tmp_path, monkeypatch):
    service = SpotifyLibraryService(FakeAuth(), SettingsStore(tmp_path))
    responses = {
        "/me/tracks": [],
        "/me/albums": [],
        "/me/playlists": [
            {
                "id": "playlist-1",
                "name": "My Playlist",
                "items": {"href": "playlist-items-url"},
            }
        ],
        "playlist-items-url": [
            {
                "item": {
                    "id": "track-1",
                    "type": "track",
                    "name": "Song",
                    "artists": [{"name": "Artist"}],
                    "album": {"name": "Album"},
                    "duration_ms": 123000,
                }
            }
        ],
    }
    monkeypatch.setattr(service, "_paginate", lambda path: responses[path])
    monkeypatch.setattr(service, "_paginate_url", lambda url: responses[url])
    groups = service.refresh()
    playlist = next(group for group in groups if group.kind == "playlist")
    assert playlist.tracks[0].title == "Song"


def test_spotify_login_can_be_cancelled(tmp_path):
    service = SpotifyAuthService(SettingsStore(tmp_path))
    service.cancel_login()
    assert service._login_cancel.is_set()
