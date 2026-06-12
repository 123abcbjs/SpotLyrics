from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import logging
import os
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from .models import LibraryGroup, LibraryTrack
from .settings import SettingsStore


class SpotifyError(RuntimeError):
    pass


class SpotifyAuthError(SpotifyError):
    pass


class SpotifyRateLimitError(SpotifyError):
    def __init__(self, retry_after: int = 1) -> None:
        self.retry_after = retry_after
        super().__init__(f"Spotify 请求过于频繁，请在 {retry_after} 秒后重试。")


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes) -> tuple[DATA_BLOB, Any]:
    buffer = ctypes.create_string_buffer(data)
    return DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


def dpapi_protect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    source, source_buffer = _blob(data)
    output = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(output.pbData)


def dpapi_unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    source, source_buffer = _blob(data)
    output = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(output.pbData)


class SpotifyAuthService:
    AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
    TOKEN_URL = "https://accounts.spotify.com/api/token"
    REDIRECT_URI = "http://127.0.0.1:43821/callback"
    SCOPES = "playlist-read-private user-library-read"

    def __init__(self, settings: SettingsStore) -> None:
        self.settings = settings
        self.token_path = settings.root / "spotify_token.bin"
        self._tokens = self._load_tokens()
        self._login_cancel = threading.Event()

    @property
    def client_id(self) -> str:
        return str(self.settings.get("spotify_client_id", "")).strip()

    @property
    def is_logged_in(self) -> bool:
        return bool(self._tokens.get("refresh_token") and self.client_id)

    def set_client_id(self, client_id: str) -> None:
        client_id = client_id.strip()
        if client_id != self.client_id:
            self.logout()
        self.settings.set("spotify_client_id", client_id)

    def login(self, timeout: int = 180) -> None:
        self._login_cancel.clear()
        if not self.client_id:
            raise SpotifyAuthError("请先填写 Spotify Client ID。")
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        state = secrets.token_urlsafe(24)
        callback: dict[str, str] = {}
        event = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                callback.update({key: value[0] for key, value in query.items() if value})
                body = "Spotify authorization completed. You can close this window."
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))
                event.set()

            def log_message(self, format, *args):
                return

        try:
            server = HTTPServer(("127.0.0.1", 43821), Handler)
        except OSError as error:
            raise SpotifyAuthError("无法启动 Spotify 登录回调端口 43821。") from error
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.REDIRECT_URI,
            "scope": self.SCOPES,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "state": state,
        }
        opened = webbrowser.open(f"{self.AUTHORIZE_URL}?{urllib.parse.urlencode(params)}")
        if not opened:
            server.shutdown()
            server.server_close()
            raise SpotifyAuthError("无法打开默认浏览器，请检查 Windows 默认浏览器设置。")
        deadline = time.monotonic() + timeout
        while not event.wait(0.25):
            if self._login_cancel.is_set() or time.monotonic() >= deadline:
                break
        server.shutdown()
        server.server_close()
        if self._login_cancel.is_set():
            raise SpotifyAuthError("Spotify 登录已取消。")
        if callback.get("state") != state or not callback.get("code"):
            raise SpotifyAuthError(callback.get("error", "Spotify 登录超时或被取消。"))
        self._tokens = self._token_request(
            {
                "client_id": self.client_id,
                "grant_type": "authorization_code",
                "code": callback["code"],
                "redirect_uri": self.REDIRECT_URI,
                "code_verifier": verifier,
            }
        )
        self._save_tokens()

    def access_token(self) -> str:
        if not self.is_logged_in:
            raise SpotifyAuthError("Spotify 尚未登录。")
        if self._tokens.get("expires_at", 0) <= time.time() + 60:
            refreshed = self._token_request(
                {
                    "client_id": self.client_id,
                    "grant_type": "refresh_token",
                    "refresh_token": self._tokens["refresh_token"],
                }
            )
            if "refresh_token" not in refreshed:
                refreshed["refresh_token"] = self._tokens["refresh_token"]
            self._tokens = refreshed
            self._save_tokens()
        return str(self._tokens["access_token"])

    def logout(self) -> None:
        self.cancel_login()
        self._tokens = {}
        try:
            self.token_path.unlink()
        except FileNotFoundError:
            pass

    def cancel_login(self) -> None:
        self._login_cancel.set()

    def _token_request(self, fields: dict[str, str]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.TOKEN_URL,
            data=urllib.parse.urlencode(fields).encode("ascii"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            raise SpotifyAuthError(f"Spotify 登录失败：HTTP {error.code}") from error
        except OSError as error:
            raise SpotifyAuthError("无法连接 Spotify 登录服务。") from error
        data["expires_at"] = time.time() + int(data.get("expires_in", 3600))
        return data

    def _save_tokens(self) -> None:
        self.settings.root.mkdir(parents=True, exist_ok=True)
        self.token_path.write_bytes(dpapi_protect(json.dumps(self._tokens).encode("utf-8")))

    def _load_tokens(self) -> dict[str, Any]:
        try:
            return json.loads(dpapi_unprotect(self.token_path.read_bytes()).decode("utf-8"))
        except (FileNotFoundError, OSError, ValueError, json.JSONDecodeError):
            return {}


class SpotifyLibraryService:
    API_ROOT = "https://api.spotify.com/v1"

    def __init__(self, auth: SpotifyAuthService, settings: SettingsStore) -> None:
        self.auth = auth
        self.cache_path = settings.root / "spotify_library.json"

    def load_cache(self) -> tuple[LibraryGroup, ...]:
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return tuple(LibraryGroup.from_dict(item) for item in payload.get("groups", []))
        except (FileNotFoundError, OSError, json.JSONDecodeError, AttributeError):
            return ()

    def refresh(self) -> tuple[LibraryGroup, ...]:
        groups: list[LibraryGroup] = []
        liked = tuple(self._track(item.get("track")) for item in self._paginate("/me/tracks"))
        groups.append(LibraryGroup("liked", "喜欢的歌曲", "liked", tuple(t for t in liked if t)))

        for item in self._paginate("/me/albums"):
            album = item.get("album") or {}
            tracks = tuple(
                self._track(track, album)
                for track in self._page_items(album.get("tracks") or {})
            )
            groups.append(
                LibraryGroup(
                    str(album.get("id", "")),
                    str(album.get("name", "未命名专辑")),
                    "album",
                    tuple(track for track in tracks if track),
                )
            )

        for playlist in self._paginate("/me/playlists"):
            playlist_id = str(playlist.get("id", ""))
            try:
                items_url = (
                    (playlist.get("items") or {}).get("href")
                    or (playlist.get("tracks") or {}).get("href")
                    or f"{self.API_ROOT}/playlists/{playlist_id}/items"
                )
                items = self._paginate_url(items_url)
                tracks = tuple(
                    self._track(item.get("item") or item.get("track"))
                    for item in items
                )
            except SpotifyError as error:
                logging.warning("Unable to read Spotify playlist %s: %s", playlist_id, error)
                tracks = ()
            groups.append(
                LibraryGroup(
                    playlist_id,
                    str(playlist.get("name", "未命名歌单")),
                    "playlist",
                    tuple(track for track in tracks if track),
                )
            )
        result = tuple(groups)
        self._save_cache(result)
        return result

    def _paginate(self, path: str) -> list[dict[str, Any]]:
        return self._paginate_url(f"{self.API_ROOT}{path}")

    def _paginate_url(self, url: str) -> list[dict[str, Any]]:
        separator = "&" if "?" in url else "?"
        return self._page_items({"items": [], "next": f"{url}{separator}limit=50"})

    def _page_items(self, first_page: dict[str, Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = list(first_page.get("items") or [])
        url: str | None = first_page.get("next")
        while url:
            payload = self._request(url)
            items.extend(payload.get("items") or [])
            url = payload.get("next")
        return items

    def _request(self, url: str) -> dict[str, Any]:
        request = urllib.request.Request(
            url, headers={"Authorization": f"Bearer {self.auth.access_token()}"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise SpotifyRateLimitError(int(error.headers.get("Retry-After", "1"))) from error
            if error.code in (401, 403):
                raise SpotifyAuthError(f"Spotify 拒绝访问：HTTP {error.code}") from error
            raise SpotifyError(f"Spotify 请求失败：HTTP {error.code}") from error
        except OSError as error:
            raise SpotifyError("无法连接 Spotify Web API。") from error

    @staticmethod
    def _track(data: dict[str, Any] | None, album_override: dict[str, Any] | None = None) -> LibraryTrack | None:
        if not data or data.get("type") not in (None, "track") or not data.get("name"):
            return None
        album = album_override or data.get("album") or {}
        artists = ", ".join(str(item.get("name", "")) for item in data.get("artists", []) if item.get("name"))
        return LibraryTrack(
            spotify_id=str(data.get("id", "")),
            title=str(data.get("name", "")),
            artist=artists,
            album=str(album.get("name", "")),
            duration_ms=int(data.get("duration_ms", 0)),
        )

    def _save_cache(self, groups: tuple[LibraryGroup, ...]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self.cache_path.parent, suffix=".tmp", text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"groups": [group.to_dict() for group in groups]}, handle, ensure_ascii=False)
            os.replace(temp_name, self.cache_path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
