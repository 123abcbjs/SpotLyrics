from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PlaybackState(str, Enum):
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass(frozen=True)
class TrackInfo:
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int = 0

    @property
    def is_empty(self) -> bool:
        return not self.title

    @property
    def display_name(self) -> str:
        if self.artist:
            return f"{self.title} - {self.artist}"
        return self.title


@dataclass(frozen=True)
class PlaybackSnapshot:
    track: TrackInfo = field(default_factory=TrackInfo)
    position_ms: int = 0
    state: PlaybackState = PlaybackState.STOPPED
    captured_monotonic: float = 0.0
    spotify_available: bool = False


@dataclass(frozen=True, order=True)
class LyricsLine:
    time_ms: int
    text: str


@dataclass(frozen=True)
class LyricsResult:
    lines: tuple[LyricsLine, ...] = ()
    source: str = ""
    instrumental: bool = False


class LyricsDownloadStatus(str, Enum):
    CACHED = "cached"
    DOWNLOADED = "downloaded"
    NOT_FOUND = "not_found"
    NETWORK_ERROR = "network_error"
    RATE_LIMITED = "rate_limited"


@dataclass(frozen=True)
class LyricsDownloadResult:
    status: LyricsDownloadStatus
    track: TrackInfo
    message: str = ""


@dataclass(frozen=True)
class LibraryTrack:
    spotify_id: str
    title: str
    artist: str
    album: str
    duration_ms: int

    def as_track_info(self) -> TrackInfo:
        return TrackInfo(self.title, self.artist, self.album, self.duration_ms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "spotify_id": self.spotify_id,
            "title": self.title,
            "artist": self.artist,
            "album": self.album,
            "duration_ms": self.duration_ms,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LibraryTrack":
        return cls(
            spotify_id=str(data.get("spotify_id", "")),
            title=str(data.get("title", "")),
            artist=str(data.get("artist", "")),
            album=str(data.get("album", "")),
            duration_ms=int(data.get("duration_ms", 0)),
        )


@dataclass(frozen=True)
class LibraryGroup:
    spotify_id: str
    name: str
    kind: str
    tracks: tuple[LibraryTrack, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "spotify_id": self.spotify_id,
            "name": self.name,
            "kind": self.kind,
            "tracks": [track.to_dict() for track in self.tracks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LibraryGroup":
        return cls(
            spotify_id=str(data.get("spotify_id", "")),
            name=str(data.get("name", "")),
            kind=str(data.get("kind", "")),
            tracks=tuple(LibraryTrack.from_dict(item) for item in data.get("tracks", [])),
        )
