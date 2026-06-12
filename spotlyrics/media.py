from __future__ import annotations

import asyncio
import logging
import threading
import time
from dataclasses import replace
from datetime import timedelta

from .models import PlaybackSnapshot, PlaybackState, TrackInfo

LOGGER = logging.getLogger(__name__)


def _milliseconds(value: timedelta | None) -> int:
    return round(value.total_seconds() * 1000) if value else 0


def _playback_state(status) -> PlaybackState:
    value = getattr(status, "value", status)
    if value == 4:
        return PlaybackState.PLAYING
    if value == 5:
        return PlaybackState.PAUSED
    return PlaybackState.STOPPED


class MediaSessionService:
    """Reads and controls the Spotify Windows System Media Transport session."""

    def __init__(self) -> None:
        self._snapshot = PlaybackSnapshot(captured_monotonic=time.monotonic())
        self._snapshot_lock = threading.Lock()
        self._session = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._thread_main, daemon=True)

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._loop:
            self._loop.call_soon_threadsafe(lambda: None)
        if self._thread.is_alive():
            self._thread.join(timeout=3)

    def snapshot(self) -> PlaybackSnapshot:
        with self._snapshot_lock:
            return self._snapshot

    def toggle_play_pause(self) -> None:
        self._schedule("try_toggle_play_pause_async")

    def next(self) -> None:
        self._schedule("try_skip_next_async")

    def previous(self) -> None:
        self._schedule("try_skip_previous_async")

    def _schedule(self, method_name: str) -> None:
        if self._loop and self._session:
            asyncio.run_coroutine_threadsafe(self._invoke(method_name), self._loop)

    async def _invoke(self, method_name: str) -> None:
        try:
            method = getattr(self._session, method_name)
            await method()
        except Exception:
            LOGGER.exception("Spotify media command failed: %s", method_name)

    def _thread_main(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._run())
        self._loop.close()

    async def _run(self) -> None:
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager,
            )
        except ImportError:
            LOGGER.exception("Windows Media Control bindings are unavailable")
            return

        manager = None
        while not self._stop.is_set():
            try:
                if manager is None:
                    manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
                self._session = self._find_spotify_session(manager.get_sessions())
                if self._session:
                    snapshot = await self._read_snapshot(self._session)
                else:
                    snapshot = PlaybackSnapshot(captured_monotonic=time.monotonic())
                with self._snapshot_lock:
                    self._snapshot = snapshot
            except Exception:
                LOGGER.exception("Failed to read Windows media session")
                manager = None
                self._session = None
            await asyncio.sleep(0.5)

    @staticmethod
    def _find_spotify_session(sessions):
        for session in sessions:
            source = str(session.source_app_user_model_id).lower()
            if "spotify" in source:
                return session
        return None

    async def _read_snapshot(self, session) -> PlaybackSnapshot:
        media = await session.try_get_media_properties_async()
        timeline = session.get_timeline_properties()
        playback = session.get_playback_info()
        state = _playback_state(playback.playback_status)

        duration_ms = _milliseconds(timeline.end_time)
        track = TrackInfo(
            title=str(media.title or ""),
            artist=str(media.artist or ""),
            album=str(media.album_title or ""),
            duration_ms=duration_ms,
        )
        previous = self.snapshot()
        if track == previous.track and not duration_ms and previous.track.duration_ms:
            track = replace(track, duration_ms=previous.track.duration_ms)
        candidate = PlaybackSnapshot(
            track=track,
            position_ms=_milliseconds(timeline.position),
            state=state,
            captured_monotonic=time.monotonic(),
            spotify_available=True,
        )
        return self._stabilize_snapshot(previous, candidate)

    @staticmethod
    def _stabilize_snapshot(
        previous: PlaybackSnapshot, candidate: PlaybackSnapshot
    ) -> PlaybackSnapshot:
        """Keep the original clock anchor while Spotify repeats a stale position."""
        if (
            previous.spotify_available
            and candidate.spotify_available
            and previous.track == candidate.track
            and previous.state == candidate.state
            and previous.position_ms == candidate.position_ms
        ):
            return previous
        return candidate
