from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .models import (
    LyricsDownloadResult,
    LyricsDownloadStatus,
    LyricsLine,
    LyricsResult,
    TrackInfo,
)
from .settings import SettingsStore


TIMESTAMP_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?]")
TAG_RE = re.compile(r"^\[(ar|ti|al|by|offset|re|ve):", re.IGNORECASE)


def track_key(track: TrackInfo) -> str:
    normalized = "|".join(
        [
            " ".join(track.title.lower().split()),
            " ".join(track.artist.lower().split()),
            str(round(track.duration_ms / 1000)),
        ]
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def parse_lrc(content: str) -> tuple[LyricsLine, ...]:
    offset_ms = 0
    offset_match = re.search(r"\[offset:([+-]?\d+)]", content, re.IGNORECASE)
    if offset_match:
        offset_ms = int(offset_match.group(1))

    lines: list[LyricsLine] = []
    for raw_line in content.splitlines():
        if TAG_RE.match(raw_line):
            continue
        timestamps = list(TIMESTAMP_RE.finditer(raw_line))
        if not timestamps:
            continue
        text = TIMESTAMP_RE.sub("", raw_line).strip()
        if not text:
            continue
        for match in timestamps:
            minute = int(match.group(1))
            second = int(match.group(2))
            fraction = match.group(3) or "0"
            millis = int(fraction.ljust(3, "0")[:3])
            time_ms = max(0, (minute * 60 + second) * 1000 + millis + offset_ms)
            lines.append(LyricsLine(time_ms=time_ms, text=text))
    return tuple(sorted(set(lines)))


class LyricsService:
    API_URL = "https://lrclib.net/api/get"

    def __init__(self, settings: SettingsStore) -> None:
        self.settings = settings
        self.cache_dir = settings.root / "lyrics"
        self.manual_dir = settings.root / "manual"

    def get(self, track: TrackInfo) -> LyricsResult:
        key = track_key(track)
        manual_path = self.settings.manual_lyrics_path(key)
        if manual_path:
            return self._read_file(manual_path, "manual")

        cache_path = self.cache_dir / f"{key}.lrc"
        if cache_path.is_file():
            return self._read_file(cache_path, "cache")

        result = self._fetch(track)
        if result.lines:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                "\n".join(
                    f"[{line.time_ms // 60000:02d}:{(line.time_ms % 60000) / 1000:06.3f}]{line.text}"
                    for line in result.lines
                ),
                encoding="utf-8",
            )
        return result

    def is_cached(self, track: TrackInfo) -> bool:
        key = track_key(track)
        return bool(
            self.settings.manual_lyrics_path(key)
            or (self.cache_dir / f"{key}.lrc").is_file()
        )

    def cached(self, track: TrackInfo) -> LyricsResult:
        key = track_key(track)
        manual_path = self.settings.manual_lyrics_path(key)
        if manual_path:
            return self._read_file(manual_path, "manual")
        cache_path = self.cache_dir / f"{key}.lrc"
        if cache_path.is_file():
            return self._read_file(cache_path, "cache")
        return LyricsResult()

    def download(self, track: TrackInfo) -> LyricsDownloadResult:
        if self.is_cached(track):
            return LyricsDownloadResult(LyricsDownloadStatus.CACHED, track)

        try:
            result = self._fetch(track, raise_errors=True)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return LyricsDownloadResult(LyricsDownloadStatus.NOT_FOUND, track)
            if error.code == 429:
                retry_after = error.headers.get("Retry-After", "1")
                return LyricsDownloadResult(
                    LyricsDownloadStatus.RATE_LIMITED,
                    track,
                    str(retry_after),
                )
            return LyricsDownloadResult(
                LyricsDownloadStatus.NETWORK_ERROR,
                track,
                f"HTTP {error.code}",
            )
        except (OSError, TimeoutError) as error:
            return LyricsDownloadResult(
                LyricsDownloadStatus.NETWORK_ERROR,
                track,
                str(error),
            )

        if not result.lines:
            return LyricsDownloadResult(LyricsDownloadStatus.NOT_FOUND, track)
        self._write_cache(track, result)
        return LyricsDownloadResult(LyricsDownloadStatus.DOWNLOADED, track)

    def import_lrc(self, track: TrackInfo, source: Path) -> LyricsResult:
        result = self._read_file(source, "manual")
        if not result.lines:
            raise ValueError("所选文件不包含有效的同步歌词时间轴。")
        self.manual_dir.mkdir(parents=True, exist_ok=True)
        destination = self.manual_dir / f"{track_key(track)}.lrc"
        shutil.copyfile(source, destination)
        self.settings.set_manual_lyrics(track_key(track), destination)
        return result

    def _read_file(self, path: Path, source: str) -> LyricsResult:
        content = path.read_text(encoding="utf-8-sig", errors="replace")
        return LyricsResult(lines=parse_lrc(content), source=source)

    def _write_cache(self, track: TrackInfo, result: LyricsResult) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / f"{track_key(track)}.lrc").write_text(
            "\n".join(
                f"[{line.time_ms // 60000:02d}:{(line.time_ms % 60000) / 1000:06.3f}]{line.text}"
                for line in result.lines
            ),
            encoding="utf-8",
        )

    def _fetch(self, track: TrackInfo, raise_errors: bool = False) -> LyricsResult:
        params = {
            "track_name": track.title,
            "artist_name": track.artist,
            "duration": str(round(track.duration_ms / 1000)),
        }
        request = urllib.request.Request(
            f"{self.API_URL}?{urllib.parse.urlencode(params)}",
            headers={"User-Agent": "SpotLyrics/0.1.0 (desktop lyrics client)"},
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            if raise_errors:
                raise
            return LyricsResult(source="unavailable")

        synced = payload.get("syncedLyrics") or ""
        return LyricsResult(
            lines=parse_lrc(synced),
            source="lrclib",
            instrumental=bool(payload.get("instrumental")),
        )
