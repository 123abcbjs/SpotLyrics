from __future__ import annotations

import logging
import os
import queue
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from PySide6.QtWidgets import QMessageBox

from .lyrics import LyricsService, track_key
from .agent_translation import (
    AgentConfigStore,
    AgentTranslationError,
    AgentTranslationService,
    CHINESE_RE,
    ModelProviderConfig,
    TranslationAgent,
)
from .media import MediaSessionService
from .models import (
    LibraryGroup,
    LibraryTrack,
    LyricsDownloadResult,
    LyricsDownloadStatus,
    LyricsResult,
    TrackInfo,
)
from .settings import SettingsStore
from .spotify import SpotifyAuthService, SpotifyLibraryService, SpotifyRateLimitError
from .startup import is_startup_enabled, set_startup_enabled
from .synchronizer import PlaybackSynchronizer
from .translations import TranslationService
from .ui import (
    AgentTranslationDialog,
    ControlCenter,
    OverlayWindow,
    TranslationDialog,
    TrayIcon,
    choose_lrc,
    show_error,
)


class SpotLyricsApplication:
    INSTANCE_NAME = "SpotLyrics.SingleInstance"

    def __init__(self) -> None:
        self.qt_app = QApplication(sys.argv)
        self.qt_app.setApplicationName("SpotLyrics")
        self.qt_app.setQuitOnLastWindowClosed(False)
        self.instance_server: QLocalServer | None = None
        self.is_secondary_instance = self._notify_existing_instance()
        if self.is_secondary_instance:
            return
        self._start_instance_server()
        self.settings = SettingsStore()
        self.media = MediaSessionService()
        self.lyrics_service = LyricsService(self.settings)
        self.spotify_auth = SpotifyAuthService(self.settings)
        self.library_service = SpotifyLibraryService(self.spotify_auth, self.settings)
        self.translation_service = TranslationService(self.settings)
        self.agent_config_store = AgentConfigStore(self.settings)
        self.agent_translation_service = AgentTranslationService()
        self.synchronizer = PlaybackSynchronizer()
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="spotlyrics")
        self.overlay = OverlayWindow()
        self.control_center = ControlCenter(self.settings.root)
        self.translation_dialog = TranslationDialog()
        self.agent_translation_dialog = AgentTranslationDialog()
        self.tray = TrayIcon()
        self.current_key = ""
        self.current_track = TrackInfo()
        self.lyrics = LyricsResult()
        self.lyrics_future: Future[LyricsResult] | None = None
        self.future_key = ""
        self.translations: dict[int, str] = {}
        self.translation_source = "user"
        self.lyrics_offset_ms = 0
        self.auth_future: Future[None] | None = None
        self.library_future: Future[tuple[LibraryGroup, ...]] | None = None
        self.download_future: Future[list[tuple[LibraryTrack, LyricsDownloadResult]]] | None = None
        self.agent_future: Future | None = None
        self.agent_task = ""
        self.pending_agent: TranslationAgent | None = None
        self.pending_agent_track = TrackInfo()
        self.pending_agent_lines = ()
        self.pending_batch_group: LibraryGroup | None = None
        self.batch_tracks: list[LibraryTrack] = []
        self.batch_total = 0
        self.batch_completed = 0
        self.batch_success = 0
        self.batch_skipped = 0
        self.batch_failed = 0
        self.batch_stop_requested = False
        self.download_progress: queue.Queue[
            tuple[int, int, LibraryTrack, LyricsDownloadResult]
        ] = queue.Queue()
        self.quitting = False
        self._connect()
        self._restore_window()
        self.timer = QTimer()
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)

    def _notify_existing_instance(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.INSTANCE_NAME)
        if not socket.waitForConnected(250):
            return False
        socket.write(b"show")
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True

    def _start_instance_server(self) -> None:
        QLocalServer.removeServer(self.INSTANCE_NAME)
        self.instance_server = QLocalServer()
        self.instance_server.newConnection.connect(self._show_from_new_instance)
        self.instance_server.listen(self.INSTANCE_NAME)

    def _show_from_new_instance(self) -> None:
        if not self.instance_server:
            return
        while self.instance_server.hasPendingConnections():
            socket = self.instance_server.nextPendingConnection()
            socket.readAll()
            socket.disconnectFromServer()
        self.show_settings()

    def _connect(self) -> None:
        self.overlay.previous_clicked.connect(self.media.previous)
        self.overlay.toggle_clicked.connect(self.media.toggle_play_pause)
        self.overlay.next_clicked.connect(self.media.next)
        self.overlay.settings_clicked.connect(self.show_settings)
        self.overlay.lock_changed.connect(self._lock_changed)
        self.tray.show_overlay.connect(self.show_overlay)
        self.tray.hide_overlay.connect(self.hide_overlay)
        self.tray.unlock_overlay.connect(lambda: self.overlay.set_locked(False))
        self.tray.import_requested.connect(self.import_lrc)
        self.tray.settings_requested.connect(self.show_settings)
        self.tray.quit_requested.connect(self.quit)
        self.control_center.import_requested.connect(self.import_lrc)
        self.control_center.show_overlay_requested.connect(self.show_overlay)
        self.control_center.hide_overlay_requested.connect(self.hide_overlay)
        self.control_center.unlock_requested.connect(lambda: self.overlay.set_locked(False))
        self.control_center.color_theme_changed.connect(self.set_color_theme)
        self.control_center.font_size_changed.connect(self.set_font_size)
        self.control_center.font_family_changed.connect(self.set_font_family)
        self.control_center.font_bold_changed.connect(self.set_font_bold)
        self.control_center.font_italic_changed.connect(self.set_font_italic)
        self.control_center.outline_color_changed.connect(self.set_outline_color)
        self.control_center.outline_width_changed.connect(self.set_outline_width)
        self.control_center.overlay_width_changed.connect(self.set_overlay_width)
        self.control_center.overlay_line_count_changed.connect(self.set_overlay_line_count)
        self.control_center.show_translations_changed.connect(self.set_show_translations)
        self.control_center.translation_source_changed.connect(self.set_translation_source)
        self.control_center.translation_requested.connect(self.show_translation_editor)
        self.control_center.edit_user_translation_requested.connect(self.edit_user_translation)
        self.control_center.edit_agent_translation_requested.connect(self.edit_agent_translation)
        self.control_center.agent_translation_requested.connect(self.show_agent_translation)
        self.control_center.startup_changed.connect(self.set_startup)
        self.control_center.offset_change_requested.connect(self.change_lyrics_offset)
        self.control_center.offset_reset_requested.connect(self.reset_lyrics_offset)
        self.translation_dialog.save_requested.connect(self.save_translations)
        self.translation_dialog.agent_save_requested.connect(self.save_agent_translations)
        self.agent_translation_dialog.provider_saved.connect(self.save_model_provider)
        self.agent_translation_dialog.test_requested.connect(self.test_model_provider)
        self.agent_translation_dialog.translate_requested.connect(self.translate_with_agent)
        self.agent_translation_dialog.agent_saved.connect(self.save_custom_agent)
        self.agent_translation_dialog.agent_deleted.connect(self.delete_custom_agent)
        library = self.control_center.library_widget
        library.client_id_saved.connect(self.save_spotify_client_id)
        library.login_requested.connect(self.login_spotify)
        library.logout_requested.connect(self.logout_spotify)
        library.refresh_requested.connect(self.refresh_library)
        library.track_download_requested.connect(self.download_track_lyrics)
        library.track_translation_requested.connect(self.open_library_translation)
        library.group_download_requested.connect(self.download_group_lyrics)
        library.group_agent_translation_requested.connect(self.request_group_agent_translation)
        library.stop_agent_translation_requested.connect(self.stop_group_agent_translation)

    def _restore_window(self) -> None:
        x = self.settings.get("overlay_x")
        y = self.settings.get("overlay_y")
        if isinstance(x, int) and isinstance(y, int):
            self.overlay.move(x, y)
        else:
            screen = QGuiApplication.primaryScreen().availableGeometry()
            self.overlay.move(
                screen.center().x() - self.overlay.width() // 2,
                screen.bottom() - self.overlay.height() - 80,
            )
        locked = bool(self.settings.get("overlay_locked", False))
        theme = str(self.settings.get("color_theme", "yellow"))
        font_size = str(self.settings.get("font_size", "large"))
        if font_size in {"small", "medium"}:
            font_size = "large"
            self.settings.set("font_size", font_size)
        font_family = str(self.settings.get("font_family", "microsoft_yahei"))
        font_bold = bool(self.settings.get("font_bold", True))
        font_italic = bool(self.settings.get("font_italic", False))
        outline_color = str(self.settings.get("outline_color", "black"))
        outline_width = int(self.settings.get("outline_width", 4))
        overlay_width = int(self.settings.get("overlay_width", 680))
        overlay_line_count = int(self.settings.get("overlay_line_count", 2))
        show_translations = bool(self.settings.get("show_translations", True))
        self.translation_source = str(self.settings.get("translation_source", "user"))
        self.lyrics_offset_ms = int(self.settings.get("lyrics_offset_ms", 0))
        self.overlay.set_color_theme(theme)
        self.overlay.set_font_size(font_size)
        self.overlay.set_font_family(font_family)
        self.overlay.set_font_bold(font_bold)
        self.overlay.set_font_italic(font_italic)
        self.overlay.set_outline_color(outline_color)
        self.overlay.set_outline_width(outline_width)
        self.overlay.set_overlay_width(overlay_width)
        self.overlay.set_line_count(overlay_line_count)
        self.overlay.set_show_translations(show_translations)
        self.control_center.set_color_theme(theme)
        self.control_center.set_font_size(font_size)
        self.control_center.set_font_family(font_family)
        self.control_center.set_font_style(font_bold, font_italic)
        self.control_center.set_outline_color(outline_color)
        self.control_center.set_outline_width(outline_width)
        self.control_center.set_overlay_width(overlay_width)
        self.control_center.set_overlay_line_count(overlay_line_count)
        self.control_center.set_show_translations(show_translations)
        self.control_center.set_translation_sources(False, False, self.translation_source)
        self.control_center.set_startup_enabled(is_startup_enabled())
        library = self.control_center.library_widget
        library.set_client_id(self.spotify_auth.client_id)
        library.set_login_state(self.spotify_auth.is_logged_in)
        cached_groups = self.library_service.load_cache()
        self._set_library_groups(cached_groups)
        if cached_groups:
            library.set_status(f"已加载本地缓存，共 {len(cached_groups)} 个分组。")
        self.overlay.set_locked(locked)
        if self.settings.get("overlay_visible", True):
            self.overlay.show()
        self.tray.update_state(self.overlay.isVisible(), locked)

    def run(self) -> int:
        if self.is_secondary_instance:
            return 0
        if not QSystemTrayIcon.isSystemTrayAvailable():
            show_error(None, "系统托盘不可用，SpotLyrics 无法启动。")
            return 1
        self.media.start()
        self.tray.show()
        self.show_settings()
        if self.spotify_auth.is_logged_in:
            self.refresh_library()
        self.timer.start()
        return self.qt_app.exec()

    def _tick(self) -> None:
        self._poll_library_tasks()
        self._poll_agent_task()
        snapshot = self.media.snapshot()
        new_key = track_key(snapshot.track) if not snapshot.track.is_empty else ""
        if new_key != self.current_key:
            self.current_key = new_key
            self.current_track = snapshot.track
            self.lyrics = LyricsResult()
            self.translations = (
                self.translation_service.load(snapshot.track, self.translation_source)
                if new_key else {}
            )
            self._update_translation_source_controls()
            if new_key:
                self.future_key = new_key
                self.lyrics_future = self.executor.submit(self.lyrics_service.get, snapshot.track)
            else:
                self.lyrics_future = None

        if self.lyrics_future and self.lyrics_future.done():
            if self.future_key == self.current_key:
                try:
                    self.lyrics = self.lyrics_future.result()
                    self._update_translation_source_controls()
                except Exception:
                    logging.exception("Lyrics lookup failed")
            self.lyrics_future = None

        if snapshot.track.is_empty:
            if snapshot.spotify_available:
                self.overlay.set_lyrics("Spotify 当前没有播放歌曲", "播放歌曲后将自动加载歌词")
                self.control_center.set_status("Spotify 已连接", "当前没有播放歌曲")
            else:
                self.overlay.set_lyrics("正在等待 Spotify 播放...", "启动 Spotify 并播放一首歌曲")
                self.control_center.set_status("正在等待 Spotify", "请启动 Spotify 并播放一首歌曲")
            return

        position = self.synchronizer.position_ms(snapshot, offset_ms=self.lyrics_offset_ms)
        current, following = self.synchronizer.current_and_next(self.lyrics.lines, position)
        if self.lyrics.instrumental:
            self.overlay.set_lyrics(snapshot.track.display_name, "纯音乐")
            lyrics_status = "纯音乐"
        elif self.lyrics.lines:
            if self.translations:
                index = self.synchronizer.current_index(self.lyrics.lines, position)
                current_line = self.lyrics.lines[index] if index >= 0 else None
                next_index = index + 1
                next_line = (
                    self.lyrics.lines[next_index] if 0 <= next_index < len(self.lyrics.lines) else None
                )
                self.overlay.set_translated_lyrics(
                    current or snapshot.track.display_name,
                    self.translations.get(current_line.time_ms, "") if current_line else "",
                    following,
                    self.translations.get(next_line.time_ms, "") if next_line else "",
                    True,
                )
            else:
                self.overlay.set_lyrics(current or snapshot.track.display_name, following)
            lyrics_status = "同步歌词已加载"
        elif self.lyrics_future:
            self.overlay.set_lyrics(snapshot.track.display_name, "正在查找同步歌词...")
            lyrics_status = "正在查找同步歌词..."
        else:
            self.overlay.set_lyrics(snapshot.track.display_name, "未找到同步歌词，可从托盘导入 LRC")
            lyrics_status = "未找到同步歌词，可手动导入 LRC"
        self.control_center.set_status(snapshot.track.display_name, lyrics_status)

    def save_spotify_client_id(self, client_id: str) -> None:
        if not client_id:
            self.control_center.library_widget.set_status("Client ID 不能为空。")
            return
        self.spotify_auth.set_client_id(client_id)
        self.control_center.library_widget.set_client_id(self.spotify_auth.client_id)
        self.control_center.library_widget.set_login_state(self.spotify_auth.is_logged_in)
        self.control_center.library_widget.set_status("Client ID 已保存。")

    def login_spotify(self) -> None:
        if self.auth_future and not self.auth_future.done():
            self.spotify_auth.cancel_login()
            self.control_center.library_widget.set_status("正在取消本次 Spotify 登录，请稍候...")
            return
        if not self.spotify_auth.client_id:
            show_error(self.control_center, "请先填写并保存 Spotify Client ID。")
            return
        self.control_center.library_widget.set_status("正在打开浏览器登录 Spotify...")
        self.control_center.library_widget.set_login_busy(True)
        self.auth_future = self.executor.submit(self.spotify_auth.login)

    def logout_spotify(self) -> None:
        self.spotify_auth.logout()
        self.control_center.library_widget.set_login_state(False)
        self.control_center.library_widget.set_status("已退出 Spotify 登录，本地音乐库缓存仍保留。")

    def refresh_library(self) -> None:
        if self.library_future and not self.library_future.done():
            return
        if not self.spotify_auth.is_logged_in:
            self.control_center.library_widget.set_status("请先登录 Spotify。")
            return
        self.control_center.library_widget.set_status("正在后台刷新 Spotify 音乐库...")
        self.library_future = self.executor.submit(self.library_service.refresh)

    def download_track_lyrics(self, track: LibraryTrack) -> None:
        if self.download_future and not self.download_future.done():
            self.control_center.library_widget.set_status("已有歌词下载任务正在进行。")
            return
        self.control_center.library_widget.set_download_progress(0, 1, f"正在下载：{track.title}")
        self._clear_download_progress()
        self.download_future = self.executor.submit(self._download_tracks, (track,))

    def download_group_lyrics(self, group: LibraryGroup) -> None:
        if self.download_future and not self.download_future.done():
            self.control_center.library_widget.set_status("已有歌词下载任务正在进行。")
            return
        self.control_center.library_widget.set_download_progress(
            0, len(group.tracks), f"正在下载 {group.name} 的歌词..."
        )
        self._clear_download_progress()
        self.download_future = self.executor.submit(self._download_tracks, group.tracks)

    def open_library_translation(self, track: LibraryTrack) -> None:
        self.control_center.show_settings_page()
        self.control_center.set_status(
            f"准备翻译：{track.title} - {track.artist}",
            "请使用“逐句编辑当前歌曲翻译”或“智能体翻译”。",
        )

    def _download_tracks(
        self, tracks: tuple[LibraryTrack, ...]
    ) -> list[tuple[LibraryTrack, LyricsDownloadResult]]:
        results: list[tuple[LibraryTrack, LyricsDownloadResult]] = []
        total = len(tracks)
        for index, track in enumerate(tracks, start=1):
            result = self.lyrics_service.download(track.as_track_info())
            if result.status == LyricsDownloadStatus.RATE_LIMITED:
                try:
                    time.sleep(min(10, max(1, int(result.message or "1"))))
                except ValueError:
                    time.sleep(2)
                result = self.lyrics_service.download(track.as_track_info())
            results.append((track, result))
            self.download_progress.put((index, total, track, result))
        return results

    def _clear_download_progress(self) -> None:
        while True:
            try:
                self.download_progress.get_nowait()
            except queue.Empty:
                return

    def _poll_library_tasks(self) -> None:
        library = self.control_center.library_widget
        download_names = {
            LyricsDownloadStatus.CACHED: "已缓存",
            LyricsDownloadStatus.DOWNLOADED: "下载成功",
            LyricsDownloadStatus.NOT_FOUND: "未找到",
            LyricsDownloadStatus.NETWORK_ERROR: "网络失败",
            LyricsDownloadStatus.RATE_LIMITED: "限流",
        }
        while True:
            try:
                current, total, track, result = self.download_progress.get_nowait()
            except queue.Empty:
                break
            library.update_track_status(track, download_names[result.status])
            library.set_download_progress(
                current,
                total,
                f"下载进度 {current}/{total}：{track.title} - {download_names[result.status]}",
            )

        if self.auth_future and self.auth_future.done():
            try:
                self.auth_future.result()
                library.set_login_state(True)
                library.set_status("Spotify 登录成功，正在刷新音乐库...")
                self.auth_future = None
                self.refresh_library()
            except Exception as error:
                logging.exception("Spotify login failed")
                library.set_status(f"Spotify 登录失败：{error}")
                library.set_login_state(self.spotify_auth.is_logged_in)
            library.set_login_busy(False)
            self.auth_future = None

        if self.library_future and self.library_future.done():
            try:
                groups = self.library_future.result()
                self._set_library_groups(groups)
                track_count = sum(len(group.tracks) for group in groups)
                library.set_status(f"音乐库刷新完成：{len(groups)} 个分组，{track_count} 首歌曲。")
            except SpotifyRateLimitError as error:
                library.set_status(f"Spotify 请求过于频繁，请在 {error.retry_after} 秒后重试。")
            except Exception as error:
                logging.exception("Spotify library refresh failed")
                library.set_status(f"音乐库刷新失败，已保留本地缓存：{error}")
            self.library_future = None

        if self.download_future and self.download_future.done():
            try:
                results = self.download_future.result()
                counts = {status: 0 for status in LyricsDownloadStatus}
                for track, result in results:
                    counts[result.status] += 1
                    library.update_track_status(track, download_names[result.status])
                library.set_download_progress(len(results), len(results))
                library.set_status(
                    "下载完成："
                    f"成功 {counts[LyricsDownloadStatus.DOWNLOADED]}，"
                    f"已缓存 {counts[LyricsDownloadStatus.CACHED]}，"
                    f"未找到 {counts[LyricsDownloadStatus.NOT_FOUND]}，"
                    f"失败 {counts[LyricsDownloadStatus.NETWORK_ERROR] + counts[LyricsDownloadStatus.RATE_LIMITED]}。"
                )
            except Exception as error:
                logging.exception("Lyrics batch download failed")
                library.set_status(f"歌词下载失败：{error}")
            self.download_future = None

    def _set_library_groups(self, groups: tuple[LibraryGroup, ...]) -> None:
        library = self.control_center.library_widget
        for group in groups:
            for track in group.tracks:
                if self.lyrics_service.is_cached(track.as_track_info()):
                    library.track_statuses[library._key(track)] = "已缓存"
                lines = self.lyrics_service.cached(track.as_track_info()).lines
                library.translation_statuses[library._key(track)] = (
                    self.translation_service.status(track.as_track_info(), lines)
                )
        library.set_groups(groups)

    def import_lrc(self) -> None:
        if self.current_track.is_empty:
            show_error(self.control_center, "Spotify 当前没有播放歌曲。")
            return
        path = choose_lrc(self.control_center)
        if not path:
            return
        try:
            self.lyrics = self.lyrics_service.import_lrc(self.current_track, path)
            self.lyrics_future = None
        except (OSError, ValueError) as error:
            show_error(self.control_center, str(error))

    def show_overlay(self) -> None:
        self.overlay.show()
        self.overlay.raise_()
        self.settings.set("overlay_visible", True)
        self.tray.update_state(True, self.overlay.locked)

    def hide_overlay(self) -> None:
        self.overlay.hide()
        self.settings.set("overlay_visible", False)
        self.tray.update_state(False, self.overlay.locked)

    def show_settings(self) -> None:
        if self.control_center.isMinimized():
            self.control_center.showNormal()
        else:
            self.control_center.show()
        self.control_center.raise_()
        self.control_center.activateWindow()

    def show_translation_editor(self) -> None:
        if self.current_track.is_empty or not self.lyrics.lines:
            show_error(self.control_center, "当前歌曲还没有可编辑的同步歌词。")
            return
        self.translation_dialog.set_song(
            self.current_track.display_name,
            self.lyrics.lines,
            self.translation_service.load(self.current_track, "user"),
        )
        self.translation_dialog.show()
        self.translation_dialog.raise_()
        self.translation_dialog.activateWindow()

    def edit_user_translation(self) -> None:
        if self.current_track.is_empty or not self.lyrics.lines:
            return
        translations = self.translation_service.load(self.current_track, "user")
        if not translations:
            return
        self.translation_dialog.set_song(
            self.current_track.display_name, self.lyrics.lines, translations
        )
        self.translation_dialog.show()
        self.translation_dialog.raise_()

    def edit_agent_translation(self) -> None:
        if self.current_track.is_empty or not self.lyrics.lines:
            return
        translations = self.translation_service.load(self.current_track, "agent")
        if not translations:
            return
        agent_id, agent_name = self.translation_service.agent_metadata(self.current_track)
        self.pending_agent = TranslationAgent(
            agent_id or "legacy-agent", agent_name or "智能体翻译", "", "", False
        )
        self.pending_agent_track = self.current_track
        self.pending_agent_lines = self.lyrics.lines
        self.translation_dialog.set_agent_preview(
            self.current_track.display_name, self.lyrics.lines, translations
        )
        self.translation_dialog.show()
        self.translation_dialog.raise_()

    def show_agent_translation(self) -> None:
        self.pending_batch_group = None
        self.agent_translation_dialog.set_batch_mode(False)
        self._refresh_agent_dialog()
        self.agent_translation_dialog.show()
        self.agent_translation_dialog.raise_()
        self.agent_translation_dialog.activateWindow()

    def _refresh_agent_dialog(self) -> None:
        agents = self.agent_config_store.agents()
        keys = {
            agent.agent_id: self.agent_config_store.api_key_for(agent.agent_id)
            for agent in agents if not agent.builtin
        }
        self.agent_translation_dialog.set_data(
            self.agent_config_store.global_provider(), agents, keys
        )

    def save_model_provider(self, config: ModelProviderConfig) -> None:
        self.agent_config_store.save_global_provider(config)
        self.agent_translation_dialog.set_status("模型配置已保存，API Key 已使用 DPAPI 加密。")

    def test_model_provider(self, config: ModelProviderConfig) -> None:
        if self.agent_future and not self.agent_future.done():
            self.agent_translation_dialog.set_status("已有模型任务正在进行。")
            return
        self.agent_translation_dialog.set_status("正在测试模型连接...")
        self.agent_translation_dialog.set_task_busy(True)
        self.agent_task = "test"
        self.agent_future = self.executor.submit(self.agent_translation_service.test_connection, config)

    def save_custom_agent(self, agent: TranslationAgent, api_key: str) -> None:
        self.agent_config_store.save_custom_agent(agent, api_key)
        self._refresh_agent_dialog()
        self.agent_translation_dialog.set_status("自定义智能体已保存。")

    def delete_custom_agent(self, agent_id: str) -> None:
        self.agent_config_store.delete_custom_agent(agent_id)
        self._refresh_agent_dialog()
        self.agent_translation_dialog.set_status("自定义智能体已删除。")

    def translate_with_agent(self, agent: TranslationAgent) -> None:
        if self.pending_batch_group:
            self.start_group_agent_translation(agent)
            return
        if self.current_track.is_empty or not self.lyrics.lines:
            show_error(self.agent_translation_dialog, "当前歌曲还没有可翻译的同步歌词。")
            return
        if self.agent_future and not self.agent_future.done():
            self.agent_translation_dialog.set_status("已有模型任务正在进行。")
            return
        provider = self.agent_config_store.provider_for(agent)
        if not provider.is_complete:
            show_error(self.agent_translation_dialog, "该智能体没有完整的模型配置。")
            return
        self.pending_agent = agent
        self.pending_agent_track = self.current_track
        self.pending_agent_lines = self.lyrics.lines
        self.agent_task = "translate"
        self.agent_translation_dialog.set_status(f"正在使用“{agent.name}”翻译当前歌曲...")
        self.agent_translation_dialog.set_task_busy(True)
        self.agent_future = self.executor.submit(
            self.agent_translation_service.translate,
            provider,
            agent,
            self.current_track,
            self.lyrics.lines,
        )

    def _poll_agent_task(self) -> None:
        if not self.agent_future or not self.agent_future.done():
            return
        future, task = self.agent_future, self.agent_task
        self.agent_future = None
        self.agent_task = ""
        try:
            result = future.result()
            if task == "test":
                self.agent_translation_dialog.set_status("模型连接测试成功。")
                self.agent_translation_dialog.set_task_busy(False)
            elif task == "translate":
                self.agent_translation_dialog.set_status("翻译完成，请在预览界面检查并确认保存。")
                self.translation_dialog.set_agent_preview(
                    self.pending_agent_track.display_name, self.pending_agent_lines, result
                )
                self.translation_dialog.show()
                self.translation_dialog.raise_()
                self.translation_dialog.activateWindow()
                self.agent_translation_dialog.set_task_busy(False)
            elif task == "batch_translate":
                translations, track, lines = result
                self.translation_service.save(
                    track.as_track_info(), lines, translations, "agent",
                    self.pending_agent.agent_id if self.pending_agent else "",
                    self.pending_agent.name if self.pending_agent else "",
                )
                self.batch_success += 1
                self.batch_completed += 1
                self.control_center.library_widget.update_translation_status(track, "可用翻译")
                self._start_next_batch_track()
        except AgentTranslationError as error:
            if task == "batch_translate":
                self.batch_failed += 1
                self.batch_completed += 1
                self._start_next_batch_track()
                return
            self.agent_translation_dialog.set_status(f"模型任务失败：{error}")
            self.agent_translation_dialog.set_task_busy(False)
            show_error(self.agent_translation_dialog, str(error))
        except Exception as error:
            logging.exception("Agent translation task failed")
            if task == "batch_translate":
                self.batch_failed += 1
                self.batch_completed += 1
                self._start_next_batch_track()
                return
            self.agent_translation_dialog.set_status(f"模型任务失败：{error}")
            self.agent_translation_dialog.set_task_busy(False)

    def request_group_agent_translation(self, group: LibraryGroup) -> None:
        if self.agent_future and not self.agent_future.done():
            show_error(self.control_center, "已有智能体翻译任务正在进行。")
            return
        answer = QMessageBox.question(
            self.control_center,
            "批量智能体翻译",
            "仅翻译已有本地同步歌词且尚无智能体译文的歌曲。\n"
            "未缓存歌词、已有智能体译文和全中文歌曲会跳过。\n"
            "批量翻译不会进入预览修改界面。是否继续？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.pending_batch_group = group
        self.agent_translation_dialog.set_batch_mode(True)
        self._refresh_agent_dialog()
        self.agent_translation_dialog.set_status(f"为“{group.name}”选择批量翻译智能体。")
        self.agent_translation_dialog.show()
        self.agent_translation_dialog.raise_()

    def start_group_agent_translation(self, agent: TranslationAgent) -> None:
        if not self.pending_batch_group:
            return
        provider = self.agent_config_store.provider_for(agent)
        if not provider.is_complete:
            show_error(self.agent_translation_dialog, "该智能体没有完整的模型配置。")
            return
        self.pending_agent = agent
        self.batch_tracks = list(self.pending_batch_group.tracks)
        self.batch_total = len(self.batch_tracks)
        self.batch_completed = self.batch_success = self.batch_skipped = self.batch_failed = 0
        self.batch_stop_requested = False
        self.agent_translation_dialog.hide()
        self._start_next_batch_track()

    def _start_next_batch_track(self) -> None:
        library = self.control_center.library_widget
        while self.batch_tracks and not self.batch_stop_requested:
            track = self.batch_tracks.pop(0)
            info = track.as_track_info()
            lines = self.lyrics_service.cached(info).lines
            if (
                not lines
                or self.translation_service.load(info, "agent")
                or not any(not CHINESE_RE.search(line.text) for line in lines)
            ):
                self.batch_skipped += 1
                self.batch_completed += 1
                continue
            library.set_agent_translation_progress(
                self.batch_completed, self.batch_total,
                f"正在翻译：{track.title}（成功 {self.batch_success}，跳过 {self.batch_skipped}，失败 {self.batch_failed}）",
                True,
            )
            provider = self.agent_config_store.provider_for(self.pending_agent)
            self.agent_task = "batch_translate"
            self.agent_future = self.executor.submit(
                self._translate_batch_track, provider, self.pending_agent, track, lines
            )
            return
        if self.batch_stop_requested or not self.batch_tracks:
            state = "已停止" if self.batch_stop_requested else "已完成"
            library.set_agent_translation_progress(
                self.batch_completed, self.batch_total,
                f"批量翻译{state}：成功 {self.batch_success}，跳过 {self.batch_skipped}，失败 {self.batch_failed}。",
                False,
            )
            self.pending_batch_group = None
            self.batch_tracks = []
            return

    def _translate_batch_track(self, provider, agent, track: LibraryTrack, lines):
        return self.agent_translation_service.translate(provider, agent, track.as_track_info(), lines), track, lines

    def stop_group_agent_translation(self) -> None:
        self.batch_stop_requested = True

    def save_translations(self, translations: dict[int, str]) -> None:
        if self.current_track.is_empty or not self.lyrics.lines:
            return
        self.translation_service.save(self.current_track, self.lyrics.lines, translations)
        if self.translation_source == "user":
            self.translations = dict(translations)
        self._update_translation_source_controls()
        self._refresh_library_translation_status(self.current_track)
        self.control_center.set_status(
            self.current_track.display_name,
            f"已保存 {len(self.translations)} 句用户翻译",
        )

    def save_agent_translations(self, translations: dict[int, str]) -> None:
        if self.pending_agent_track.is_empty or not self.pending_agent_lines or not self.pending_agent:
            return
        self.translation_service.save(
            self.pending_agent_track,
            self.pending_agent_lines,
            translations,
            "agent",
            self.pending_agent.agent_id,
            self.pending_agent.name,
        )
        if track_key(self.pending_agent_track) == self.current_key:
            self.translation_source = "agent"
            self.translations = dict(translations)
        self.settings.set("translation_source", "agent")
        self._update_translation_source_controls()
        self._refresh_library_translation_status(self.pending_agent_track)
        self.control_center.set_status(
            self.pending_agent_track.display_name,
            f"已保存“{self.pending_agent.name}”生成的智能体翻译",
        )
        self.translation_dialog.close()

    def _lock_changed(self, locked: bool) -> None:
        self.settings.set("overlay_locked", locked)
        self.tray.update_state(self.overlay.isVisible(), locked)

    def set_color_theme(self, theme_key: str) -> None:
        self.overlay.set_color_theme(theme_key)
        self.settings.set("color_theme", theme_key)

    def set_font_size(self, size_key: str) -> None:
        self.overlay.set_font_size(size_key)
        self.settings.set("font_size", size_key)

    def set_font_family(self, family_key: str) -> None:
        self.overlay.set_font_family(family_key)
        self.settings.set("font_family", family_key)

    def set_font_bold(self, enabled: bool) -> None:
        self.overlay.set_font_bold(enabled)
        self.control_center.set_font_style(enabled, self.overlay._font_italic)
        self.settings.set("font_bold", enabled)

    def set_font_italic(self, enabled: bool) -> None:
        self.overlay.set_font_italic(enabled)
        self.control_center.set_font_style(self.overlay._font_bold, enabled)
        self.settings.set("font_italic", enabled)

    def set_outline_color(self, color_key: str) -> None:
        self.overlay.set_outline_color(color_key)
        self.settings.set("outline_color", color_key)

    def set_outline_width(self, width: int) -> None:
        self.overlay.set_outline_width(width)
        self.settings.set("outline_width", width)

    def set_overlay_width(self, width: int) -> None:
        self.overlay.set_overlay_width(width)
        self.settings.set("overlay_width", width)

    def set_overlay_line_count(self, count: int) -> None:
        self.overlay.set_line_count(count)
        self.settings.set("overlay_line_count", count)

    def set_show_translations(self, enabled: bool) -> None:
        self.overlay.set_show_translations(enabled)
        self.settings.set("show_translations", enabled)

    def set_translation_source(self, source: str) -> None:
        if source not in {"user", "agent"} or self.current_track.is_empty:
            return
        user_available, agent_available = self.translation_service.available_sources(
            self.current_track
        )
        if (source == "user" and not user_available) or (source == "agent" and not agent_available):
            self._update_translation_source_controls()
            return
        self.translation_source = source
        self.translations = self.translation_service.load(self.current_track, source)
        self.settings.set("translation_source", source)
        self._update_translation_source_controls()

    def _update_translation_source_controls(self) -> None:
        if self.current_track.is_empty:
            self.control_center.set_translation_sources(False, False, self.translation_source)
            self.control_center.set_translation_edit_available(False, False)
            return
        user_available, agent_available = self.translation_service.available_sources(
            self.current_track
        )
        self.control_center.set_translation_sources(
            user_available, agent_available, self.translation_source
        )
        self.control_center.set_translation_edit_available(
            bool(user_available and self.lyrics.lines),
            bool(agent_available and self.lyrics.lines),
        )

    def _refresh_library_translation_status(self, track: TrackInfo) -> None:
        if track.is_empty:
            return
        status = self.translation_service.status(track, self.lyrics.lines)
        for group in self.control_center.library_widget.groups:
            for library_track in group.tracks:
                if track_key(library_track.as_track_info()) == track_key(track):
                    self.control_center.library_widget.update_translation_status(
                        library_track, status
                    )

    def set_startup(self, enabled: bool) -> None:
        try:
            set_startup_enabled(enabled)
            self.settings.set("startup_enabled", enabled)
        except OSError as error:
            self.control_center.set_startup_enabled(not enabled)
            show_error(self.control_center, f"无法修改开机启动：{error}")

    def change_lyrics_offset(self, delta_ms: int) -> None:
        self.lyrics_offset_ms = max(-5000, min(5000, self.lyrics_offset_ms + delta_ms))
        self.settings.set("lyrics_offset_ms", self.lyrics_offset_ms)

    def reset_lyrics_offset(self) -> None:
        self.lyrics_offset_ms = 0
        self.settings.set("lyrics_offset_ms", 0)

    def quit(self) -> None:
        if self.quitting:
            return
        self.quitting = True
        self.spotify_auth.cancel_login()
        self.settings.update(
            {
                "overlay_x": self.overlay.x(),
                "overlay_y": self.overlay.y(),
                "overlay_visible": self.overlay.isVisible(),
                "overlay_locked": self.overlay.locked,
            }
        )
        self.timer.stop()
        self.media.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.tray.hide()
        if self.instance_server:
            self.instance_server.close()
            QLocalServer.removeServer(self.INSTANCE_NAME)
        self.qt_app.quit()
        QTimer.singleShot(250, lambda: os._exit(0))


def main() -> int:
    log_root = SettingsStore().root
    log_root.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(log_root / "spotlyrics.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return SpotLyricsApplication().run()
