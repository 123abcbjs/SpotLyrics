from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .lyrics import track_key
from .models import LyricsLine, TrackInfo
from .settings import SettingsStore
from .agent_translation import CHINESE_RE


class TranslationService:
    """Stores user-authored, timestamp-aligned translations locally."""

    def __init__(self, settings: SettingsStore) -> None:
        self.directory = settings.root / "translations"
        self.agent_directory = settings.root / "agent_translations"

    def load(self, track: TrackInfo, source: str = "user") -> dict[int, str]:
        path = self._path(track, source)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}
        if not isinstance(payload, dict):
            return {}
        if source == "agent" and isinstance(payload.get("translations"), dict):
            payload = payload["translations"]
        result: dict[int, str] = {}
        for timestamp, text in payload.items():
            if isinstance(text, str) and text.strip():
                try:
                    result[int(timestamp)] = text.strip()
                except ValueError:
                    continue
        return result

    def save(
        self,
        track: TrackInfo,
        lines: tuple[LyricsLine, ...],
        translations: dict[int, str],
        source: str = "user",
        agent_id: str = "",
        agent_name: str = "",
    ) -> None:
        valid_times = {line.time_ms for line in lines}
        cleaned = {
            str(timestamp): text.strip()
            for timestamp, text in translations.items()
            if timestamp in valid_times and text.strip()
        }
        path = self._path(track, source)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp", text=True)
        try:
            payload: dict = cleaned
            if source == "agent":
                payload = {"agent_id": agent_id, "agent_name": agent_name, "translations": cleaned}
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(temp_name, path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    def status(self, track: TrackInfo, lines: tuple[LyricsLine, ...]) -> str:
        if not lines:
            return "无翻译"
        user_count = len(self.load(track, "user"))
        agent_count = len(self.load(track, "agent"))
        agent_target_count = sum(not CHINESE_RE.search(line.text) for line in lines)
        if user_count >= len(lines) or (agent_target_count > 0 and agent_count >= agent_target_count):
            return "可用翻译"
        if user_count > 0 or agent_count > 0:
            return "部分翻译"
        return "无翻译"

    def available_sources(self, track: TrackInfo) -> tuple[bool, bool]:
        return bool(self.load(track, "user")), bool(self.load(track, "agent"))

    def agent_metadata(self, track: TrackInfo) -> tuple[str, str]:
        try:
            payload = json.loads(self._path(track, "agent").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return "", ""
        if not isinstance(payload, dict):
            return "", ""
        return str(payload.get("agent_id", "")), str(payload.get("agent_name", ""))

    def _path(self, track: TrackInfo, source: str = "user") -> Path:
        directory = self.agent_directory if source == "agent" else self.directory
        return directory / f"{track_key(track)}.json"
