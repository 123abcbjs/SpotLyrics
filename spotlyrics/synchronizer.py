from __future__ import annotations

import bisect
import time

from .models import LyricsLine, PlaybackSnapshot, PlaybackState


class PlaybackSynchronizer:
    def position_ms(
        self,
        snapshot: PlaybackSnapshot,
        now: float | None = None,
        offset_ms: int = 0,
    ) -> int:
        position = snapshot.position_ms
        if snapshot.state == PlaybackState.PLAYING:
            current = now if now is not None else time.monotonic()
            position += max(0, int((current - snapshot.captured_monotonic) * 1000))
        position += offset_ms
        if snapshot.track.duration_ms:
            position = min(position, snapshot.track.duration_ms)
        return max(0, position)

    def current_and_next(
        self, lines: tuple[LyricsLine, ...], position_ms: int
    ) -> tuple[str, str]:
        index = self.current_index(lines, position_ms)
        if not lines:
            return "", ""
        if index < 0:
            return "", lines[0].text
        current = lines[index].text
        following = lines[index + 1].text if index + 1 < len(lines) else ""
        return current, following

    def current_index(self, lines: tuple[LyricsLine, ...], position_ms: int) -> int:
        if not lines:
            return -1
        timestamps = [line.time_ms for line in lines]
        return bisect.bisect_right(timestamps, position_ms) - 1
