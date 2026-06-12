from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any


DEFAULTS: dict[str, Any] = {
    "overlay_x": None,
    "overlay_y": None,
    "overlay_visible": True,
    "overlay_locked": False,
    "color_theme": "yellow",
    "font_size": "large",
    "font_family": "microsoft_yahei",
    "font_bold": True,
    "font_italic": False,
    "outline_color": "black",
    "outline_width": 4,
    "overlay_width": 680,
    "overlay_line_count": 2,
    "show_translations": True,
    "translation_source": "user",
    "lyrics_offset_ms": 0,
    "spotify_client_id": "",
    "startup_enabled": False,
    "manual_lyrics": {},
}


def app_data_dir() -> Path:
    root = os.environ.get("LOCALAPPDATA")
    if root:
        return Path(root) / "SpotLyrics"
    return Path.home() / ".spotlyrics"


class SettingsStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or app_data_dir()
        self.path = self.root / "settings.json"
        self._lock = threading.RLock()
        self._data = dict(DEFAULTS)
        self._load()

    def _load(self) -> None:
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self._data.update(loaded)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._save()

    def update(self, values: dict[str, Any]) -> None:
        with self._lock:
            self._data.update(values)
            self._save()

    def manual_lyrics_path(self, track_key: str) -> Path | None:
        paths = self.get("manual_lyrics", {})
        raw = paths.get(track_key) if isinstance(paths, dict) else None
        if raw and Path(raw).is_file():
            return Path(raw)
        return None

    def set_manual_lyrics(self, track_key: str, path: Path) -> None:
        paths = dict(self.get("manual_lyrics", {}))
        paths[track_key] = str(path)
        self.set("manual_lyrics", paths)

    def _save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self.root, suffix=".tmp", text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            os.replace(temp_name, self.path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
