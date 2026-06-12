from __future__ import annotations

import ctypes
import os
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QComboBox,
    QFileDialog,
    QGraphicsDropShadowEffect,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .lyrics import track_key
from .models import LibraryGroup, LibraryTrack
from .agent_translation import ModelProviderConfig, TranslationAgent


COLOR_THEMES = {
    "yellow": ("暖黄", "#FFD54A", "#D6AA32"),
    "green": ("Spotify 绿", "#5BE38C", "#42A968"),
    "cyan": ("青蓝", "#62D8FF", "#3F9DBD"),
    "pink": ("柔粉", "#FF8FCB", "#BF6598"),
    "orange": ("活力橙", "#FFAA45", "#D97A25"),
    "purple": ("梦幻紫", "#C49BFF", "#8D6BC4"),
    "red": ("珊瑚红", "#FF7B7B", "#C65252"),
    "lime": ("荧光绿", "#B9F45D", "#79AE39"),
    "blue": ("亮蓝", "#7CAEFF", "#527CC2"),
    "white": ("柔和白", "#FFF8E8", "#C9C2B5"),
    "deep_gold": ("深金", "#B8860B", "#D4A72C"),
    "deep_blue": ("深蓝", "#2454A6", "#4E79C7"),
    "ink_green": ("墨绿", "#176B4A", "#3E9170"),
    "wine_red": ("酒红", "#8B2742", "#B04A66"),
    "deep_purple": ("深紫", "#63398B", "#8A5EAE"),
    "copper": ("铜棕", "#9A572F", "#C0784D"),
}

FONT_SIZES = {
    "comfortable": ("适中", 28, 21),
    "large": ("大", 34, 25),
    "extra_large": ("特大", 42, 30),
    "huge": ("超大", 52, 36),
    "massive": ("巨幅", 64, 44),
}

FONT_FAMILIES = {
    "microsoft_yahei": ("微软雅黑", "Microsoft YaHei UI"),
    "simhei": ("黑体", "SimHei"),
    "kaiti": ("楷体", "KaiTi"),
    "fangsong": ("仿宋", "FangSong"),
    "dengxian": ("等线", "DengXian"),
    "segoe_ui": ("Segoe UI", "Segoe UI"),
    "arial": ("Arial", "Arial"),
    "georgia": ("Georgia", "Georgia"),
    "times_new_roman": ("Times New Roman", "Times New Roman"),
    "trebuchet": ("Trebuchet MS", "Trebuchet MS"),
}

OUTLINE_COLORS = {
    "black": ("黑色描边", "#000000"),
    "dark_gray": ("深灰描边", "#252A33"),
    "white": ("白色描边", "#FFFFFF"),
    "green": ("绿色描边", "#158A4B"),
    "blue": ("蓝色描边", "#245EAD"),
    "purple": ("紫色描边", "#7040A0"),
    "red": ("红色描边", "#9C3030"),
}

OVERLAY_WIDTHS = {
    520: "紧凑（520）",
    680: "标准（680）",
    820: "宽（820）",
    1000: "超宽（1000）",
    1200: "最大（1200）",
}


def overlay_style(
    current_color: str,
    next_color: str,
    current_size: int,
    next_size: int,
    font_family: str,
    bold: bool,
    italic: bool,
) -> str:
    weight = 700 if bold else 400
    font_style = "italic" if italic else "normal"
    return f"""
    QWidget#overlay {{
    background-color: rgba(10, 12, 17, 235);
    border: 1px solid rgba(255, 255, 255, 45);
    border-radius: 18px;
    }}
    QLabel#current {{
    color: {current_color};
    font-size: {current_size}px;
    font-family: "{font_family}";
    font-weight: {weight};
    font-style: {font_style};
    }}
QLabel#next {{
    color: {next_color};
    font-size: {next_size}px;
    font-family: "{font_family}";
    font-weight: {weight};
    font-style: {font_style};
}}
QLabel#translationCurrent {{
    color: {current_color};
    font-size: {next_size}px;
    font-family: "{font_family}";
    font-weight: {weight};
    font-style: {font_style};
}}
QLabel#translationNext {{
    color: {next_color};
    font-size: {next_size}px;
    font-family: "{font_family}";
    font-weight: {weight};
    font-style: {font_style};
}}
    QWidget#overlayControls QPushButton {{
    background-color: transparent;
    border: none;
    color: #D6DBE2;
    min-width: 52px;
    min-height: 27px;
    padding: 0 6px;
    font-size: 12px;
    font-weight: 600;
    }}
    QWidget#overlayControls QPushButton:hover {{
    background-color: transparent;
    color: #5BE38C;
    }}
    QWidget#overlayControls QPushButton:pressed {{
    color: #2A9E60;
    }}
    QWidget#overlayControls {{
    background-color: rgba(24, 29, 37, 190);
    border-radius: 12px;
    }}
"""


def app_icon() -> QIcon:
    path = Path(__file__).resolve().parent.parent / "assets" / "icon.svg"
    return QIcon(str(path))


class OverlayWindow(QWidget):
    previous_clicked = Signal()
    toggle_clicked = Signal()
    next_clicked = Signal()
    settings_clicked = Signal()
    lock_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("overlay")
        self.setWindowTitle("SpotLyrics")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(420, 126)
        self.resize(680, 165)
        self._drag_origin: QPoint | None = None
        self._locked = False
        self._color_theme = "yellow"
        self._font_size = "large"
        self._font_family = "microsoft_yahei"
        self._font_bold = True
        self._font_italic = False
        self._outline_color = "black"
        self._outline_width = 4
        self._line_count = 2
        self._show_translations = True
        self._translated = False
        self._hide_controls_timer = QTimer(self)
        self._hide_controls_timer.setSingleShot(True)
        self._hide_controls_timer.setInterval(180)
        self._hide_controls_timer.timeout.connect(self._hide_controls_if_outside)

        self.current_label = QLabel("正在等待 Spotify 播放...")
        self.current_label.setObjectName("current")
        self.current_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.current_label.setWordWrap(True)
        self.next_label = QLabel("启动 Spotify 并播放一首歌曲")
        self.next_label.setObjectName("next")
        self.next_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_label.setWordWrap(True)
        self.current_translation_label = QLabel()
        self.current_translation_label.setObjectName("translationCurrent")
        self.current_translation_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.current_translation_label.setWordWrap(True)
        self.next_translation_label = QLabel()
        self.next_translation_label.setObjectName("translationNext")
        self.next_translation_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_translation_label.setWordWrap(True)
        self.current_translation_label.hide()
        self.next_translation_label.hide()

        self.controls = QWidget()
        self.controls.setObjectName("overlayControls")
        controls_layout = QHBoxLayout(self.controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(6)
        controls_layout.addStretch()
        for text, tooltip, signal in [
            ("上一首", "上一首", self.previous_clicked),
            ("播放暂停", "播放 / 暂停", self.toggle_clicked),
            ("下一首", "下一首", self.next_clicked),
            ("设置", "设置", self.settings_clicked),
        ]:
            button = QPushButton(text)
            button.setToolTip(tooltip)
            button.clicked.connect(signal.emit)
            controls_layout.addWidget(button)
        lock_button = QPushButton("锁定")
        lock_button.setToolTip("锁定并启用鼠标穿透")
        lock_button.clicked.connect(lambda: self.set_locked(True))
        controls_layout.addWidget(lock_button)
        controls_layout.addStretch()
        self.controls.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 15, 24, 12)
        layout.setSpacing(3)
        layout.addWidget(self.current_label)
        layout.addWidget(self.current_translation_label)
        layout.addWidget(self.next_label)
        layout.addWidget(self.next_translation_label)
        layout.addWidget(self.controls)
        self.set_color_theme("yellow")

    @property
    def locked(self) -> bool:
        return self._locked

    def set_lyrics(self, current: str, following: str) -> None:
        self.set_translated_lyrics(current, "", following, "", False)

    def set_translated_lyrics(
        self,
        current: str,
        current_translation: str,
        following: str,
        following_translation: str,
        translated: bool,
    ) -> None:
        self.current_label.setText(current)
        self.next_label.setText(following)
        self.current_translation_label.setText(current_translation)
        self.next_translation_label.setText(following_translation)
        self.current_translation_label.setMinimumHeight(20 if translated else 0)
        self.next_translation_label.setMinimumHeight(20 if translated else 0)
        self.current_translation_label.setVisible(translated and self._show_translations)
        self.next_translation_label.setVisible(
            translated and self._show_translations and self._line_count == 2
        )
        self.next_label.setVisible(self._line_count == 2)
        self._translated = translated
        self._update_dynamic_height()

    def set_overlay_width(self, width: int) -> None:
        width = max(420, min(1400, int(width)))
        self.resize(width, self.height())
        self._update_dynamic_height()

    def _update_dynamic_height(self) -> None:
        content_width = max(300, self.width() - 48)
        labels = [self.current_label]
        if self._show_translations and self._translated:
            labels.append(self.current_translation_label)
        if self._line_count == 2:
            labels.append(self.next_label)
            if self._show_translations and self._translated:
                labels.append(self.next_translation_label)
        text_height = sum(
            label.fontMetrics().boundingRect(
                0,
                0,
                content_width,
                1000,
                int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter),
                label.text() or " ",
            ).height()
            for label in labels
        )
        controls_height = 39 if self.controls.isVisible() else 0
        visible_translation = self._translated and self._show_translations
        if self._line_count == 1:
            minimum = 150 if visible_translation else 126
        else:
            minimum = 220 if visible_translation else 165
        self.resize(self.width(), max(minimum, text_height + controls_height + 54))

    def set_color_theme(self, theme_key: str) -> None:
        self._color_theme = theme_key if theme_key in COLOR_THEMES else "yellow"
        self._apply_appearance()

    def set_font_size(self, size_key: str) -> None:
        self._font_size = size_key if size_key in FONT_SIZES else "large"
        self._apply_appearance()

    def set_font_family(self, family_key: str) -> None:
        self._font_family = family_key if family_key in FONT_FAMILIES else "microsoft_yahei"
        self._apply_appearance()

    def set_font_bold(self, enabled: bool) -> None:
        self._font_bold = enabled
        self._apply_appearance()

    def set_font_italic(self, enabled: bool) -> None:
        self._font_italic = enabled
        self._apply_appearance()

    def set_outline_color(self, color_key: str) -> None:
        self._outline_color = color_key if color_key in OUTLINE_COLORS else "black"
        self._apply_outline()

    def set_outline_width(self, width: int) -> None:
        self._outline_width = max(0, min(12, int(width)))
        self._apply_outline()

    def _apply_outline(self) -> None:
        color = QColor(OUTLINE_COLORS[self._outline_color][1])
        for label in (
            self.current_label,
            self.next_label,
            self.current_translation_label,
            self.next_translation_label,
        ):
            effect = QGraphicsDropShadowEffect(label)
            effect.setBlurRadius(self._outline_width)
            effect.setOffset(0, 0)
            effect.setColor(color)
            label.setGraphicsEffect(effect)

    def set_show_translations(self, enabled: bool) -> None:
        self._show_translations = enabled
        self.current_translation_label.setVisible(self._translated and enabled)
        self.next_translation_label.setVisible(
            self._translated and enabled and self._line_count == 2
        )
        self._update_dynamic_height()

    def set_line_count(self, count: int) -> None:
        self._line_count = 1 if int(count) == 1 else 2
        self.next_label.setVisible(self._line_count == 2)
        self.next_translation_label.setVisible(
            self._translated and self._show_translations and self._line_count == 2
        )
        self._update_dynamic_height()

    def _apply_appearance(self) -> None:
        theme = COLOR_THEMES[self._color_theme]
        sizes = FONT_SIZES[self._font_size]
        family = FONT_FAMILIES[self._font_family][1]
        self.setStyleSheet(
            overlay_style(
                theme[1], theme[2], sizes[1], sizes[2], family, self._font_bold, self._font_italic
            )
        )

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self.controls.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, locked)
        self._set_native_click_through(locked)
        self.lock_changed.emit(locked)

    def _set_native_click_through(self, enabled: bool) -> None:
        if os.name != "nt":
            return
        hwnd = int(self.winId())
        get_style = ctypes.windll.user32.GetWindowLongPtrW
        set_style = ctypes.windll.user32.SetWindowLongPtrW
        ex_style = get_style(hwnd, -20)
        transparent = 0x00000020
        set_style(hwnd, -20, ex_style | transparent if enabled else ex_style & ~transparent)

    def enterEvent(self, event) -> None:
        if not self._locked:
            self._hide_controls_timer.stop()
            self.controls.show()
            self._update_dynamic_height()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hide_controls_timer.start()
        super().leaveEvent(event)

    def _hide_controls_if_outside(self) -> None:
        if not self._locked and not self.frameGeometry().contains(QCursor.pos()):
            self.controls.hide()
            self._update_dynamic_height()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._locked:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()


class LibraryWidget(QWidget):
    DASHBOARD_URL = "https://developer.spotify.com/dashboard"
    REDIRECT_URI = "http://127.0.0.1:43821/callback"
    client_id_saved = Signal(str)
    login_requested = Signal()
    logout_requested = Signal()
    refresh_requested = Signal()
    track_download_requested = Signal(object)
    track_translation_requested = Signal(object)
    group_download_requested = Signal(object)
    group_agent_translation_requested = Signal(object)
    stop_agent_translation_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("libraryRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.groups: tuple[LibraryGroup, ...] = ()
        self.current_group: LibraryGroup | None = None
        self.track_statuses: dict[str, str] = {}
        self.translation_statuses: dict[str, str] = {}

        self.client_id_edit = QLineEdit()
        self.client_id_edit.setPlaceholderText("在 Spotify 开发者后台的应用页面复制 Client ID 到这里")
        self.save_client_id_button = QPushButton("保存 Client ID")
        self.save_client_id_button.clicked.connect(
            lambda: self.client_id_saved.emit(self.client_id_edit.text().strip())
        )
        self.login_button = QPushButton("登录 Spotify")
        self.login_button.clicked.connect(self._login)
        self.logout_button = QPushButton("退出登录")
        self.logout_button.clicked.connect(self.logout_requested.emit)
        self.refresh_button = QPushButton("刷新音乐库")
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        auth_row = QHBoxLayout()
        auth_row.addWidget(self.client_id_edit, 1)
        auth_row.addWidget(self.save_client_id_button)
        auth_row.addWidget(self.login_button)
        auth_row.addWidget(self.logout_button)
        auth_row.addWidget(self.refresh_button)
        self.auth_widget = QWidget()
        self.auth_widget.setLayout(auth_row)

        help_label = QLabel(
            "<b>首次使用音乐库：</b> "
            "1. 打开 Spotify 开发者后台并创建应用，选择 Web API；"
            "2. 在应用 Settings 中添加下方回调地址；"
            "3. 从应用页面复制 Client ID 到输入框；"
            "4. 点击“登录 Spotify”。<br>"
            "<b>Client ID 是 Spotify 给这个应用生成的公开标识，不是账号、密码，也不是 Client Secret。</b>"
        )
        help_label.setWordWrap(True)
        help_label.setStyleSheet(
            "background: #171b22; color: #ffffff; padding: 12px; border-radius: 8px;"
        )
        dashboard_button = QPushButton("打开 Spotify 开发者后台")
        dashboard_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.DASHBOARD_URL))
        )
        redirect_label = QLabel(f"必须添加的回调地址：{self.REDIRECT_URI}")
        redirect_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        copy_redirect_button = QPushButton("复制回调地址")
        copy_redirect_button.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(self.REDIRECT_URI)
        )
        help_row = QHBoxLayout()
        help_row.addWidget(dashboard_button)
        help_row.addWidget(redirect_label, 1)
        help_row.addWidget(copy_redirect_button)

        self.status_label = QLabel("填写 Client ID 并登录后可同步 Spotify 音乐库。")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "background: #F0F2F5; color: #1A1A1A; padding: 10px 12px; "
            "border-radius: 8px; font-size: 14px;"
        )

        self.group_list = QListWidget()
        self.group_list.setSpacing(8)
        self.group_list.itemClicked.connect(self._group_selected)
        self.group_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; outline: none; }"
            "QListWidget::item { background: #DCE6EA; color: #172126; border-radius: 12px;"
            " padding: 14px; margin: 2px 0; font-size: 15px; }"
            "QListWidget::item:hover { background: #C9DADF; color: #0F181C; }"
            "QListWidget::item:selected { background: #C7E8D3; color: #102218;"
            " border: 1px solid #45A96B; }"
        )

        self.track_list = QListWidget()
        self.track_list.setSpacing(8)
        self.track_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; outline: none; }"
            "QListWidget::item { background: transparent; border: none; }"
        )
        self.track_cards: dict[str, tuple[QLabel, QPushButton]] = {}
        self.group_label = QLabel("请选择歌单、专辑或喜欢的歌曲")
        self.group_label.setStyleSheet("font-size: 24px; font-weight: 700; color: #111111;")
        self.back_button = QPushButton("← 返回音乐库")
        self.back_button.clicked.connect(self.show_home)
        self.download_all_button = QPushButton("全部下载")
        self.download_all_button.setEnabled(False)
        self.download_all_button.clicked.connect(self._download_group)
        self.translate_all_button = QPushButton("智能体翻译所有歌曲")
        self.translate_all_button.setEnabled(False)
        self.translate_all_button.clicked.connect(self._translate_group)
        self.stop_translation_button = QPushButton("停止翻译")
        self.stop_translation_button.hide()
        self.stop_translation_button.clicked.connect(self.stop_agent_translation_requested.emit)
        group_header = QHBoxLayout()
        group_header.addWidget(self.back_button)
        group_header.addWidget(self.group_label, 1)
        group_header.addWidget(self.stop_translation_button)
        group_header.addWidget(self.translate_all_button)
        group_header.addWidget(self.download_all_button)

        self.progress = QProgressBar()
        self.progress.hide()
        home = QWidget()
        home.setObjectName("libraryHome")
        home.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        home_layout = QVBoxLayout(home)
        home_layout.setContentsMargins(24, 20, 24, 16)
        home_title = QLabel("你的音乐库")
        home_title.setObjectName("libraryHomeTitle")
        home_title.setStyleSheet("font-size: 28px; font-weight: 800; color: #111111;")
        home_description = QLabel("喜欢的歌曲、你创建的歌单和收藏专辑")
        home_description.setObjectName("libraryHomeDescription")
        home_description.setStyleSheet("font-size: 15px; color: #333333;")
        home_layout.addWidget(home_title)
        home_layout.addWidget(home_description)
        home_layout.addWidget(self.auth_widget)
        home_layout.addWidget(self.status_label)
        home_layout.addWidget(self.group_list, 1)

        detail = QWidget()
        detail.setObjectName("libraryDetail")
        detail.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(24, 20, 24, 16)
        detail_layout.addLayout(group_header)
        detail_layout.addWidget(self.track_list, 1)
        detail_layout.addWidget(self.progress)

        self.library_pages = QStackedWidget()
        self.library_pages.addWidget(home)
        self.library_pages.addWidget(detail)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.library_pages)
        self.setStyleSheet(
            "QWidget#libraryRoot, QWidget#libraryHome, QWidget#libraryDetail { background-color: palette(window); }"
            "QLabel { color: #202020; }"
            "QLabel#libraryHomeTitle { color: #111111; }"
            "QLabel#libraryHomeDescription { color: #333333; }"
            "QLineEdit { background: white; color: #111111; border: 1px solid #B8BEC7;"
            " border-radius: 8px; padding: 8px; selection-background-color: #1ED760; }"
            "QPushButton { background: #E7EBEF; color: #111111; border: none; border-radius: 8px; padding: 8px 12px; }"
            "QPushButton:hover { background: #2A9E60; color: white; }"
            "QPushButton:pressed { background: #1F7D4C; padding-top: 10px; }"
            "QPushButton:disabled { background: #EEF0F2; color: #9A9FA5; }"
        )

    @staticmethod
    def _key(track: LibraryTrack) -> str:
        return track_key(track.as_track_info())

    def set_client_id(self, client_id: str) -> None:
        self.client_id_edit.setText(client_id)

    def set_login_state(self, logged_in: bool) -> None:
        self.login_button.setText("重新登录" if logged_in else "登录 Spotify")
        self.login_button.setEnabled(True)
        self.logout_button.setEnabled(logged_in)
        self.refresh_button.setEnabled(logged_in)
        self.auth_widget.setVisible(not logged_in)

    def set_login_busy(self, busy: bool) -> None:
        self.login_button.setText("取消登录" if busy else "登录 Spotify")
        self.save_client_id_button.setEnabled(not busy)

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _login(self) -> None:
        self.client_id_saved.emit(self.client_id_edit.text().strip())
        self.login_requested.emit()

    def set_groups(self, groups: tuple[LibraryGroup, ...]) -> None:
        self.groups = groups
        self.group_list.clear()
        labels = {"liked": "喜欢的歌曲", "playlist": "你的歌单", "album": "收藏专辑"}
        icons = {"liked": "♥", "playlist": "♫", "album": "▣"}
        for kind in ("liked", "playlist", "album"):
            matching = [group for group in groups if group.kind == kind]
            if not matching:
                continue
            section = QListWidgetItem(labels[kind])
            section.setFlags(Qt.ItemFlag.NoItemFlags)
            section.setForeground(QColor("#B3B3B3"))
            section.setSizeHint(section.sizeHint().expandedTo(QSize(0, 34)))
            self.group_list.addItem(section)
            for group in matching:
                item = QListWidgetItem(
                    f"{icons[kind]}   {group.name}\n      {len(group.tracks)} 首歌曲"
                )
                item.setData(Qt.ItemDataRole.UserRole, group)
                item.setSizeHint(item.sizeHint().expandedTo(QSize(0, 66)))
                self.group_list.addItem(item)
        if self.current_group:
            refreshed = next(
                (group for group in groups if group.spotify_id == self.current_group.spotify_id),
                None,
            )
            if refreshed:
                self.show_group(refreshed)

    def show_home(self) -> None:
        self.library_pages.setCurrentIndex(0)

    def _group_selected(self, item: QListWidgetItem | None) -> None:
        group = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not isinstance(group, LibraryGroup):
            return
        self.show_group(group)

    def show_group(self, group: LibraryGroup) -> None:
        self.current_group = group
        kind = {"liked": "喜欢的歌曲", "playlist": "歌单", "album": "收藏专辑"}.get(group.kind, "")
        self.group_label.setText(f"{group.name}  ·  {kind}  ·  {len(group.tracks)} 首")
        self.download_all_button.setEnabled(bool(group.tracks))
        self.translate_all_button.setEnabled(bool(group.tracks))
        self.track_list.clear()
        self.track_cards.clear()
        for track in group.tracks:
            duration = f"{track.duration_ms // 60000}:{track.duration_ms // 1000 % 60:02d}"
            status = self.track_statuses.get(self._key(track), "未下载")
            card = QWidget()
            card.setObjectName("trackCard")
            card.setStyleSheet(
                "QWidget#trackCard { background: #E7EEF1; border: 1px solid #CEDADF;"
                " border-radius: 12px; }"
            )
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(16, 12, 12, 12)
            info = QVBoxLayout()
            title = QLabel(track.title)
            title.setStyleSheet("font-size: 16px; font-weight: 700; color: #172126;")
            artist = QLabel(f"{track.artist}  ·  {track.album}  ·  {duration}")
            artist.setStyleSheet("font-size: 12px; color: #55636A;")
            info.addWidget(title)
            info.addWidget(artist)
            card_layout.addLayout(info, 1)
            status_label = QLabel(status)
            status_label.setStyleSheet("color: #455A64; font-size: 13px;")
            card_layout.addWidget(status_label)
            download_button = QPushButton("下载歌词")
            download_button.clicked.connect(
                lambda checked=False, selected=track: self.track_download_requested.emit(selected)
            )
            translate_button = QPushButton(
                self.translation_statuses.get(self._key(track), "无翻译")
            )
            translate_button.clicked.connect(
                lambda checked=False, selected=track: self.track_translation_requested.emit(selected)
            )
            card_layout.addWidget(download_button)
            card_layout.addWidget(translate_button)
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 78))
            self.track_list.addItem(item)
            self.track_list.setItemWidget(item, card)
            self.track_cards[self._key(track)] = (status_label, translate_button)
        self.library_pages.setCurrentIndex(1)

    def update_track_status(self, track: LibraryTrack, status: str) -> None:
        self.track_statuses[self._key(track)] = status
        if not self.current_group:
            return
        card = self.track_cards.get(self._key(track))
        if card:
            card[0].setText(status)

    def update_translation_status(self, track: LibraryTrack, status: str) -> None:
        self.translation_statuses[self._key(track)] = status
        card = self.track_cards.get(self._key(track))
        if card:
            card[1].setText(status)

    def set_download_progress(self, current: int, total: int, text: str = "") -> None:
        self.progress.setVisible(total > 0 and current < total)
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(current)
        self.progress.setFormat(f"{current}/{total}（%p%）" if total else "0/0")
        if text:
            self.status_label.setText(text)

    def set_agent_translation_progress(
        self, current: int, total: int, text: str, running: bool
    ) -> None:
        self.progress.setVisible(running or total > 0)
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(current)
        self.progress.setFormat(f"{current}/{total}（%p%）" if total else "0/0")
        self.status_label.setText(text)
        self.stop_translation_button.setVisible(running)
        self.translate_all_button.setEnabled(not running and bool(self.current_group))

    def _download_group(self) -> None:
        if self.current_group:
            self.group_download_requested.emit(self.current_group)

    def _translate_group(self) -> None:
        if self.current_group:
            self.group_agent_translation_requested.emit(self.current_group)


class ControlCenter(QDialog):
    import_requested = Signal()
    show_overlay_requested = Signal()
    hide_overlay_requested = Signal()
    unlock_requested = Signal()
    color_theme_changed = Signal(str)
    font_size_changed = Signal(str)
    font_family_changed = Signal(str)
    font_bold_changed = Signal(bool)
    font_italic_changed = Signal(bool)
    outline_color_changed = Signal(str)
    outline_width_changed = Signal(int)
    overlay_width_changed = Signal(int)
    overlay_line_count_changed = Signal(int)
    show_translations_changed = Signal(bool)
    translation_source_changed = Signal(str)
    translation_requested = Signal()
    edit_user_translation_requested = Signal()
    edit_agent_translation_requested = Signal()
    agent_translation_requested = Signal()
    startup_changed = Signal(bool)
    offset_change_requested = Signal(int)
    offset_reset_requested = Signal()

    def __init__(self, data_path: Path) -> None:
        super().__init__()
        self.setWindowTitle("SpotLyrics 控制中心")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(900, 620)
        title = QLabel("SpotLyrics")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        description = QLabel(
            "桌面 Spotify 实时悬浮歌词\n"
            "打开 Spotify 并播放歌曲，歌词会自动出现。"
        )
        description.setWordWrap(True)
        self.status_label = QLabel("正在等待 Spotify...")
        self.status_label.setStyleSheet(
            "background: #171b22; color: #ffffff; padding: 16px; "
            "border-radius: 10px; font-size: 15px;"
        )
        self.status_label.setWordWrap(True)

        show_button = QPushButton("显示桌面歌词")
        show_button.clicked.connect(self.show_overlay_requested.emit)
        hide_button = QPushButton("隐藏桌面歌词")
        hide_button.clicked.connect(self.hide_overlay_requested.emit)
        unlock_button = QPushButton("解锁悬浮窗")
        unlock_button.clicked.connect(self.unlock_requested.emit)
        for button, complete in (
            (show_button, "✓ 已显示"),
            (hide_button, "✓ 已隐藏"),
            (unlock_button, "✓ 已解锁"),
        ):
            button.setMinimumHeight(40)
            original = button.text()
            button.clicked.connect(
                lambda checked=False, target=button, text=complete, reset=original: self._button_feedback(
                    target, text, reset
                )
            )
        overlay_buttons = QHBoxLayout()
        overlay_buttons.setContentsMargins(0, 0, 0, 0)
        overlay_buttons.setAlignment(Qt.AlignmentFlag.AlignCenter)
        overlay_buttons.addWidget(show_button)
        overlay_buttons.addWidget(hide_button)
        overlay_buttons.addWidget(unlock_button)
        overlay_card = QWidget()
        overlay_card.setObjectName("lyricsDisplayCard")
        overlay_card.setLayout(overlay_buttons)

        color_label = QLabel("歌词颜色")
        self.color_combo = QComboBox()
        for key, theme in COLOR_THEMES.items():
            self.color_combo.addItem(theme[0], key)
        self.color_combo.currentIndexChanged.connect(self._emit_color_theme)
        color_row = QHBoxLayout()
        color_row.addWidget(color_label)
        color_row.addWidget(self.color_combo, 1)

        size_label = QLabel("歌词字号")
        self.size_combo = QComboBox()
        for key, size in FONT_SIZES.items():
            self.size_combo.addItem(size[0], key)
        self.size_combo.currentIndexChanged.connect(self._emit_font_size)
        size_row = QHBoxLayout()
        size_row.addWidget(size_label)
        size_row.addWidget(self.size_combo, 1)

        family_label = QLabel("歌词字体")
        self.family_combo = QComboBox()
        for key, family in FONT_FAMILIES.items():
            self.family_combo.addItem(family[0], key)
        self.family_combo.currentIndexChanged.connect(self._emit_font_family)
        family_row = QHBoxLayout()
        family_row.addWidget(family_label)
        family_row.addWidget(self.family_combo, 1)

        outline_label = QLabel("描边颜色")
        self.outline_combo = QComboBox()
        for key, outline in OUTLINE_COLORS.items():
            self.outline_combo.addItem(outline[0], key)
        self.outline_combo.currentIndexChanged.connect(self._emit_outline_color)
        outline_row = QHBoxLayout()
        outline_row.addWidget(outline_label)
        outline_row.addWidget(self.outline_combo, 1)

        outline_width_label = QLabel("描边粗细")
        self.outline_width_combo = QComboBox()
        for width, label in ((0, "关闭"), (2, "细"), (4, "标准"), (7, "粗"), (10, "很粗")):
            self.outline_width_combo.addItem(label, width)
        self.outline_width_combo.currentIndexChanged.connect(self._emit_outline_width)
        outline_width_row = QHBoxLayout()
        outline_width_row.addWidget(outline_width_label)
        outline_width_row.addWidget(self.outline_width_combo, 1)

        self.bold_button = QPushButton("B  加粗")
        self.bold_button.setCheckable(True)
        self.bold_button.clicked.connect(
            lambda: self.font_bold_changed.emit(self.bold_button.isChecked())
        )
        self.italic_button = QPushButton("I  斜体")
        self.italic_button.setCheckable(True)
        self.italic_button.clicked.connect(
            lambda: self.font_italic_changed.emit(self.italic_button.isChecked())
        )
        style_row = QHBoxLayout()
        style_row.addWidget(QLabel("歌词样式"))
        style_row.addWidget(self.bold_button)
        style_row.addWidget(self.italic_button)
        style_row.addStretch()

        width_label = QLabel("悬浮窗宽度")
        self.width_combo = QComboBox()
        for width, label in OVERLAY_WIDTHS.items():
            self.width_combo.addItem(label, width)
        self.width_combo.currentIndexChanged.connect(self._emit_overlay_width)
        width_row = QHBoxLayout()
        width_row.addWidget(width_label)
        width_row.addWidget(self.width_combo, 1)

        self.show_translations_checkbox = QCheckBox("显示歌词翻译")
        self.show_translations_checkbox.toggled.connect(self.show_translations_changed.emit)
        line_count_label = QLabel("悬浮窗歌词行数")
        self.line_count_combo = QComboBox()
        self.line_count_combo.addItem("仅显示当前歌词（一行）", 1)
        self.line_count_combo.addItem("显示当前和下一句（两行）", 2)
        self.line_count_combo.currentIndexChanged.connect(self._emit_line_count)
        line_count_row = QHBoxLayout()
        line_count_row.addWidget(line_count_label)
        line_count_row.addWidget(self.line_count_combo, 1)

        offset_label = QLabel("歌词时间微调")
        advance_button = QPushButton("+0.25 秒")
        advance_button.clicked.connect(lambda: self.offset_change_requested.emit(250))
        advance_small_button = QPushButton("+0.1 秒")
        advance_small_button.clicked.connect(lambda: self.offset_change_requested.emit(100))
        delay_button = QPushButton("-0.25 秒")
        delay_button.clicked.connect(lambda: self.offset_change_requested.emit(-250))
        delay_small_button = QPushButton("-0.1 秒")
        delay_small_button.clicked.connect(lambda: self.offset_change_requested.emit(-100))
        reset_offset_button = QPushButton("重置")
        reset_offset_button.clicked.connect(self.offset_reset_requested.emit)
        offset_row = QHBoxLayout()
        offset_row.addWidget(offset_label)
        offset_row.addWidget(delay_button)
        offset_row.addWidget(delay_small_button)
        offset_row.addWidget(reset_offset_button)
        offset_row.addWidget(advance_small_button)
        offset_row.addWidget(advance_button)

        path_label = QLabel(f"数据目录：{data_path}")
        path_label.setWordWrap(True)
        path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        import_button = QPushButton("为当前歌曲导入 LRC")
        import_button.clicked.connect(self.import_requested.emit)
        translate_button = QPushButton("逐句编辑当前歌曲翻译")
        translate_button.clicked.connect(self.translation_requested.emit)
        self.edit_user_translation_button = QPushButton("修改用户翻译")
        self.edit_user_translation_button.setEnabled(False)
        self.edit_user_translation_button.clicked.connect(self.edit_user_translation_requested.emit)
        self.edit_agent_translation_button = QPushButton("修改智能体翻译")
        self.edit_agent_translation_button.setEnabled(False)
        self.edit_agent_translation_button.clicked.connect(self.edit_agent_translation_requested.emit)
        agent_translate_button = QPushButton("智能体翻译当前歌曲")
        agent_translate_button.setToolTip("配置不同风格的歌词翻译智能体")
        agent_translate_button.clicked.connect(self.agent_translation_requested.emit)
        close_button = QPushButton("关闭到托盘")
        close_button.clicked.connect(self.close)
        self.startup_checkbox = QCheckBox("开机时自动启动 SpotLyrics")
        self.startup_checkbox.toggled.connect(self.startup_changed.emit)
        translation_source_label = QLabel("当前歌曲翻译来源")
        self.user_translation_button = QPushButton("用户翻译")
        self.agent_translation_button = QPushButton("智能体翻译")
        self.user_translation_button.setCheckable(True)
        self.agent_translation_button.setCheckable(True)
        self.translation_source_group = QButtonGroup(self)
        self.translation_source_group.setExclusive(True)
        self.translation_source_group.addButton(self.user_translation_button)
        self.translation_source_group.addButton(self.agent_translation_button)
        self.user_translation_button.clicked.connect(
            lambda: self.translation_source_changed.emit("user")
        )
        self.agent_translation_button.clicked.connect(
            lambda: self.translation_source_changed.emit("agent")
        )
        translation_source_row = QHBoxLayout()
        translation_source_row.addWidget(translation_source_label)
        translation_source_row.addWidget(self.user_translation_button)
        translation_source_row.addWidget(self.agent_translation_button)
        translation_source_row.addStretch()
        lyrics_page = QWidget()
        lyrics_layout = QVBoxLayout(lyrics_page)
        lyrics_layout.setContentsMargins(30, 30, 30, 30)
        lyrics_layout.setSpacing(18)
        lyrics_title = QLabel("歌词显示")
        lyrics_title.setStyleSheet("font-size: 24px; font-weight: 700;")
        lyrics_layout.addWidget(lyrics_title)
        lyrics_layout.addWidget(QLabel("调整悬浮歌词的颜色、字体和文字效果。"))
        lyrics_layout.addWidget(overlay_card)
        lyrics_layout.addLayout(color_row)
        lyrics_layout.addLayout(outline_row)
        lyrics_layout.addLayout(outline_width_row)
        lyrics_layout.addLayout(family_row)
        lyrics_layout.addLayout(size_row)
        lyrics_layout.addLayout(width_row)
        lyrics_layout.addLayout(line_count_row)
        lyrics_layout.addWidget(self.show_translations_checkbox)
        lyrics_layout.addLayout(style_row)
        lyrics_layout.addStretch()
        lyrics_page.setStyleSheet(
            "QWidget#lyricsDisplayCard { background: #E8EEF1; border: 1px solid #C8D4DA;"
            " border-radius: 14px; padding: 8px; }"
            "QWidget#lyricsDisplayCard QPushButton { padding: 0 12px; text-align: center; }"
            "QComboBox { min-height: 30px; padding: 3px 8px; }"
            "QPushButton { min-height: 32px; border-radius: 8px; padding: 4px 12px; }"
            "QPushButton:checked { background: #2A9E60; color: white; }"
            "QPushButton[feedback='true'] { background: #2A9E60; color: white; font-weight: 700; }"
        )

        settings_page = QWidget()
        settings_layout = QVBoxLayout(settings_page)
        settings_layout.setContentsMargins(24, 24, 24, 24)
        settings_layout.setSpacing(14)
        settings_layout.addWidget(title)
        settings_layout.addWidget(description)
        settings_layout.addWidget(self.status_label)
        settings_layout.addLayout(offset_row)
        settings_layout.addLayout(translation_source_row)
        settings_layout.addWidget(path_label)
        settings_layout.addWidget(self.startup_checkbox)
        settings_layout.addStretch()
        tools_card = QWidget()
        tools_card.setObjectName("settingsToolsCard")
        tools_layout = QHBoxLayout(tools_card)
        tools_layout.setContentsMargins(12, 12, 12, 12)
        tools_layout.setSpacing(10)
        tools_layout.addWidget(translate_button)
        tools_layout.addWidget(self.edit_user_translation_button)
        tools_layout.addWidget(self.edit_agent_translation_button)
        tools_layout.addWidget(agent_translate_button)
        tools_layout.addWidget(import_button)
        settings_layout.addWidget(tools_card)
        settings_layout.addWidget(close_button)
        settings_page.setStyleSheet(
            "QWidget#settingsToolsCard { background: #E8EEF1; border: 1px solid #C8D4DA;"
            " border-radius: 12px; }"
            "QWidget#settingsToolsCard QPushButton { min-height: 38px; border-radius: 9px;"
            " background: #D8E3E8; padding: 4px 12px; }"
            "QWidget#settingsToolsCard QPushButton:hover { background: #C7E8D3; }"
            "QWidget#settingsToolsCard QPushButton:pressed { background: #76B98D; padding-top: 6px; }"
            "QCheckBox { spacing: 8px; font-size: 14px; }"
            "QPushButton:checked { background: #2A9E60; color: white; font-weight: 700; }"
            "QPushButton { min-height: 34px; border-radius: 8px; padding: 4px 12px; }"
        )

        self.library_widget = LibraryWidget()
        self.pages = QStackedWidget()
        self.pages.addWidget(lyrics_page)
        self.pages.addWidget(settings_page)
        self.pages.addWidget(self.library_widget)

        nav = QWidget()
        nav.setObjectName("bottomNav")
        nav_layout = QHBoxLayout(nav)
        nav_layout.setContentsMargins(12, 8, 12, 8)
        nav_layout.setSpacing(8)
        self.nav_buttons = []
        nav_group = QButtonGroup(self)
        nav_group.setExclusive(True)
        for index, label in enumerate(("歌词显示", "设置", "音乐库")):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setMinimumHeight(46)
            button.clicked.connect(lambda checked=False, page=index: self.pages.setCurrentIndex(page))
            nav_group.addButton(button)
            nav_layout.addWidget(button, 1)
            self.nav_buttons.append(button)
        self.nav_buttons[0].setChecked(True)
        nav.setStyleSheet(
            "QWidget#bottomNav { background: #11151C; border-top: 1px solid #303744; }"
            "QPushButton { border: none; border-radius: 10px; color: #AEB6C3; font-size: 15px; }"
            "QPushButton:checked { background: #2A9E60; color: white; font-weight: 700; }"
            "QPushButton:hover { background: #25303A; color: white; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.pages, 1)
        layout.addWidget(nav)

    def set_status(self, primary: str, secondary: str = "") -> None:
        self.status_label.setText(f"{primary}\n{secondary}".strip())

    def _button_feedback(self, button: QPushButton, complete: str, original: str) -> None:
        button.setText(complete)
        button.setProperty("feedback", True)
        button.style().unpolish(button)
        button.style().polish(button)
        QTimer.singleShot(1000, lambda: self._reset_button_feedback(button, original))

    @staticmethod
    def _reset_button_feedback(button: QPushButton, original: str) -> None:
        button.setText(original)
        button.setProperty("feedback", False)
        button.style().unpolish(button)
        button.style().polish(button)

    def set_color_theme(self, theme_key: str) -> None:
        index = self.color_combo.findData(theme_key)
        self.color_combo.setCurrentIndex(index if index >= 0 else 0)

    def _emit_color_theme(self) -> None:
        self.color_theme_changed.emit(str(self.color_combo.currentData()))

    def set_font_size(self, size_key: str) -> None:
        index = self.size_combo.findData(size_key)
        fallback = self.size_combo.findData("large")
        self.size_combo.setCurrentIndex(index if index >= 0 else fallback)

    def _emit_font_size(self) -> None:
        self.font_size_changed.emit(str(self.size_combo.currentData()))

    def set_font_family(self, family_key: str) -> None:
        index = self.family_combo.findData(family_key)
        self.family_combo.setCurrentIndex(index if index >= 0 else 0)

    def _emit_font_family(self) -> None:
        self.font_family_changed.emit(str(self.family_combo.currentData()))

    def set_font_style(self, bold: bool, italic: bool) -> None:
        self.bold_button.setChecked(bold)
        self.italic_button.setChecked(italic)

    def set_outline_color(self, color_key: str) -> None:
        index = self.outline_combo.findData(color_key)
        self.outline_combo.setCurrentIndex(index if index >= 0 else 0)

    def _emit_outline_color(self) -> None:
        self.outline_color_changed.emit(str(self.outline_combo.currentData()))

    def set_outline_width(self, width: int) -> None:
        index = self.outline_width_combo.findData(width)
        self.outline_width_combo.setCurrentIndex(index if index >= 0 else 2)

    def _emit_outline_width(self) -> None:
        self.outline_width_changed.emit(int(self.outline_width_combo.currentData()))

    def set_overlay_width(self, width: int) -> None:
        index = self.width_combo.findData(width)
        self.width_combo.setCurrentIndex(index if index >= 0 else 1)

    def _emit_overlay_width(self) -> None:
        self.overlay_width_changed.emit(int(self.width_combo.currentData()))

    def set_overlay_line_count(self, count: int) -> None:
        index = self.line_count_combo.findData(count)
        self.line_count_combo.setCurrentIndex(index if index >= 0 else 1)

    def _emit_line_count(self) -> None:
        self.overlay_line_count_changed.emit(int(self.line_count_combo.currentData()))

    def set_show_translations(self, enabled: bool) -> None:
        self.show_translations_checkbox.blockSignals(True)
        self.show_translations_checkbox.setChecked(enabled)
        self.show_translations_checkbox.blockSignals(False)

    def set_translation_sources(
        self, user_available: bool, agent_available: bool, selected: str
    ) -> None:
        self.user_translation_button.setEnabled(user_available)
        self.agent_translation_button.setEnabled(agent_available)
        self.translation_source_group.setExclusive(False)
        self.user_translation_button.setChecked(selected == "user" and user_available)
        self.agent_translation_button.setChecked(selected == "agent" and agent_available)
        self.translation_source_group.setExclusive(True)

    def set_translation_edit_available(self, user_available: bool, agent_available: bool) -> None:
        self.edit_user_translation_button.setEnabled(user_available)
        self.edit_agent_translation_button.setEnabled(agent_available)

    def set_startup_enabled(self, enabled: bool) -> None:
        self.startup_checkbox.blockSignals(True)
        self.startup_checkbox.setChecked(enabled)
        self.startup_checkbox.blockSignals(False)

    def show_settings_page(self) -> None:
        self.pages.setCurrentIndex(1)
        self.nav_buttons[1].setChecked(True)

    def closeEvent(self, event) -> None:
        event.accept()


class AgentTranslationDialog(QDialog):
    provider_saved = Signal(object)
    test_requested = Signal(object)
    translate_requested = Signal(object)
    agent_saved = Signal(object, str)
    agent_deleted = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("SpotLyrics 智能体翻译")
        self.setWindowIcon(app_icon())
        self.resize(760, 680)
        self._agents: tuple[TranslationAgent, ...] = ()
        self._keys: dict[str, str] = {}
        self._batch_mode = False
        self._action_buttons: list[QPushButton] = []
        title = QLabel("智能体列表")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        provider_card = QWidget()
        provider_card.setObjectName("agentCard")
        provider_layout = QVBoxLayout(provider_card)
        provider_layout.addWidget(QLabel("模型配置（OpenAI 兼容接口）"))
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("例如：https://api.deepseek.com/v1")
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("API Key 使用 Windows DPAPI 加密保存在本机")
        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("模型名称")
        provider_layout.addWidget(self.base_url_edit)
        provider_layout.addWidget(self.api_key_edit)
        provider_layout.addWidget(self.model_edit)
        provider_buttons = QHBoxLayout()
        self.save_provider_button = QPushButton("保存模型配置")
        self.save_provider_button.clicked.connect(
            lambda: self._emit_with_feedback(
                self.save_provider_button, "已保存", self.provider_saved, self.provider_config()
            )
        )
        self.test_provider_button = QPushButton("测试连接")
        self.test_provider_button.clicked.connect(lambda: self.test_requested.emit(self.provider_config()))
        provider_buttons.addWidget(self.save_provider_button)
        provider_buttons.addWidget(self.test_provider_button)
        self._action_buttons.extend([self.save_provider_button, self.test_provider_button])
        provider_buttons.addStretch()
        provider_layout.addLayout(provider_buttons)
        self.status_label = QLabel("SpotLyrics 不提供模型 API，请使用你自己的接口与 API Key。")
        self.status_label.setWordWrap(True)
        self.agent_list = QListWidget()
        self.agent_list.setSpacing(8)
        self.add_button = QPushButton("+ 自定义智能体")
        self.add_button.clicked.connect(lambda: self._edit_agent(None))
        self._action_buttons.append(self.add_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(title)
        layout.addWidget(provider_card)
        layout.addWidget(self.status_label)
        layout.addWidget(self.agent_list, 1)
        layout.addWidget(self.add_button)
        self.setStyleSheet(
            "QWidget#agentCard { background:#E7EEF1; border:1px solid #CEDADF; border-radius:12px; }"
            "QListWidget { border:none; background:transparent; }"
            "QListWidget::item { border:none; background:transparent; }"
            "QPushButton { min-height:32px; border-radius:8px; padding:4px 12px; }"
            "QPushButton:hover { background:#BBDCC8; }"
            "QPushButton:pressed { background:#79B691; padding-top:6px; }"
            "QPushButton:disabled { background:#E2E6E8; color:#969DA2; }"
            "QPushButton[feedback='true'] { background:#2A9E60; color:white; font-weight:700; }"
        )

    def provider_config(self) -> ModelProviderConfig:
        return ModelProviderConfig(
            self.base_url_edit.text().strip(),
            self.model_edit.text().strip(),
            self.api_key_edit.text().strip(),
        )

    def set_data(
        self,
        provider: ModelProviderConfig,
        agents: tuple[TranslationAgent, ...],
        keys: dict[str, str] | None = None,
    ) -> None:
        self.base_url_edit.setText(provider.base_url)
        self.api_key_edit.setText(provider.api_key)
        self.model_edit.setText(provider.model)
        self._agents = agents
        self._keys = keys or {}
        self._action_buttons = [
            self.save_provider_button, self.test_provider_button, self.add_button
        ]
        self.agent_list.clear()
        for agent in agents:
            card = QWidget()
            card.setObjectName("agentCard")
            row = QHBoxLayout(card)
            info = QVBoxLayout()
            name = QLabel(agent.name)
            name.setStyleSheet("font-size:16px;font-weight:700;color:#172126;")
            description = QLabel(agent.description)
            description.setStyleSheet("font-size:12px;color:#55636A;")
            description.setWordWrap(True)
            info.addWidget(name)
            info.addWidget(description)
            row.addLayout(info, 1)
            translate = QPushButton("批量使用此智能体" if self._batch_mode else "使用此智能体翻译")
            translate.clicked.connect(
                lambda checked=False, selected=agent: self.translate_requested.emit(selected)
            )
            self._action_buttons.append(translate)
            row.addWidget(translate)
            if not agent.builtin:
                edit = QPushButton("编辑")
                edit.clicked.connect(lambda checked=False, selected=agent: self._edit_agent(selected))
                delete = QPushButton("删除")
                delete.clicked.connect(lambda checked=False, selected=agent: self._confirm_delete(selected))
                row.addWidget(edit)
                row.addWidget(delete)
                self._action_buttons.extend([edit, delete])
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 88))
            self.agent_list.addItem(item)
            self.agent_list.setItemWidget(item, card)

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_batch_mode(self, enabled: bool) -> None:
        self._batch_mode = enabled
        self.setWindowTitle("SpotLyrics 批量智能体翻译" if enabled else "SpotLyrics 智能体翻译")

    def set_task_busy(self, busy: bool, text: str = "") -> None:
        for button in self._action_buttons:
            button.setEnabled(not busy)
        if text:
            self.status_label.setText(text)

    def _emit_with_feedback(self, button: QPushButton, done: str, signal, value) -> None:
        original = button.text()
        signal.emit(value)
        button.setText(done)
        button.setProperty("feedback", True)
        button.style().unpolish(button)
        button.style().polish(button)
        QTimer.singleShot(900, lambda: self._reset_feedback(button, original))

    @staticmethod
    def _reset_feedback(button: QPushButton, original: str) -> None:
        button.setText(original)
        button.setProperty("feedback", False)
        button.style().unpolish(button)
        button.style().polish(button)

    def _edit_agent(self, agent: TranslationAgent | None) -> None:
        editor = AgentEditorDialog(agent, self._keys.get(agent.agent_id, "") if agent else "", self)
        editor.saved.connect(self.agent_saved.emit)
        editor.exec()

    def _confirm_delete(self, agent: TranslationAgent) -> None:
        answer = QMessageBox.question(
            self, "删除智能体", f"确定删除自定义智能体“{agent.name}”吗？"
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.agent_deleted.emit(agent.agent_id)


class AgentEditorDialog(QDialog):
    saved = Signal(object, str)

    def __init__(self, agent: TranslationAgent | None, api_key: str, parent=None) -> None:
        super().__init__(parent)
        self.agent = agent
        self.setWindowTitle("自定义翻译智能体")
        self.resize(600, 600)
        self.name_edit = QLineEdit(agent.name if agent else "")
        self.description_edit = QLineEdit(agent.description if agent else "")
        self.prompt_edit = QTextEdit(agent.system_prompt if agent else "")
        self.use_global = QCheckBox("继承全局模型配置")
        self.use_global.setChecked(agent.use_global_provider if agent else True)
        self.base_url_edit = QLineEdit(agent.base_url if agent else "")
        self.model_edit = QLineEdit(agent.model if agent else "")
        self.api_key_edit = QLineEdit(api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.use_global.toggled.connect(self._update_provider_fields)
        save = QPushButton("保存自定义智能体")
        save.clicked.connect(self._save)
        layout = QVBoxLayout(self)
        for label, widget in (
            ("智能体名称", self.name_edit),
            ("风格描述", self.description_edit),
            ("系统提示词", self.prompt_edit),
        ):
            layout.addWidget(QLabel(label))
            layout.addWidget(widget)
        layout.addWidget(self.use_global)
        layout.addWidget(QLabel("独立 Base URL"))
        layout.addWidget(self.base_url_edit)
        layout.addWidget(QLabel("独立模型名称"))
        layout.addWidget(self.model_edit)
        layout.addWidget(QLabel("独立 API Key"))
        layout.addWidget(self.api_key_edit)
        layout.addWidget(save)
        self._update_provider_fields()

    def _update_provider_fields(self) -> None:
        enabled = not self.use_global.isChecked()
        for widget in (self.base_url_edit, self.model_edit, self.api_key_edit):
            widget.setEnabled(enabled)

    def _save(self) -> None:
        if not self.name_edit.text().strip() or not self.prompt_edit.toPlainText().strip():
            show_error(self, "智能体名称和系统提示词不能为空。")
            return
        agent = TranslationAgent(
            self.agent.agent_id if self.agent else "",
            self.name_edit.text().strip(),
            self.description_edit.text().strip(),
            self.prompt_edit.toPlainText().strip(),
            False,
            self.use_global.isChecked(),
            self.base_url_edit.text().strip(),
            self.model_edit.text().strip(),
        )
        self.saved.emit(agent, self.api_key_edit.text().strip())
        self.accept()


class TranslationDialog(QDialog):
    save_requested = Signal(object)
    agent_save_requested = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._timestamps: list[int] = []
        self._agent_preview = False
        self.setWindowTitle("SpotLyrics 逐句翻译")
        self.setWindowIcon(app_icon())
        self.resize(820, 600)
        self.track_label = QLabel("当前没有可编辑的歌词")
        self.track_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        help_label = QLabel("在右侧逐句输入翻译。留空表示该句没有翻译，保存后立即显示。")
        help_label.setWordWrap(True)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["原文", "用户翻译"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.save_button = QPushButton("保存翻译")
        self.save_button.clicked.connect(self._save)
        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.save_button)
        buttons.addWidget(close_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(self.track_label)
        layout.addWidget(help_label)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

    def set_song(
        self, track_name: str, lines: tuple, translations: dict[int, str]
    ) -> None:
        self._agent_preview = False
        self.save_button.setText("保存翻译")
        self.table.setHorizontalHeaderLabels(["原文", "用户翻译"])
        self._set_rows(track_name, lines, translations)

    def set_agent_preview(
        self, track_name: str, lines: tuple, translations: dict[int, str]
    ) -> None:
        self._agent_preview = True
        self.save_button.setText("确认并保存智能体翻译")
        self.table.setHorizontalHeaderLabels(["原文", "智能体译文（可修改）"])
        self._set_rows(track_name, lines, translations)

    def _set_rows(self, track_name: str, lines: tuple, translations: dict[int, str]) -> None:
        self.track_label.setText(track_name)
        self._timestamps = [line.time_ms for line in lines]
        self.table.setRowCount(len(lines))
        for row, line in enumerate(lines):
            original = QTableWidgetItem(line.text)
            original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, original)
            self.table.setItem(row, 1, QTableWidgetItem(translations.get(line.time_ms, "")))

    def _save(self) -> None:
        translations: dict[int, str] = {}
        for row in range(self.table.rowCount()):
            translated = self.table.item(row, 1)
            text = translated.text().strip() if translated else ""
            if text:
                translations[self._timestamps[row]] = text
        if self._agent_preview:
            self.agent_save_requested.emit(translations)
        else:
            self.save_requested.emit(translations)


class TrayIcon(QSystemTrayIcon):
    show_overlay = Signal()
    hide_overlay = Signal()
    unlock_overlay = Signal()
    import_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()

    def __init__(self) -> None:
        super().__init__(app_icon())
        self.setToolTip("SpotLyrics")
        menu = QMenu()
        self.show_action = QAction("显示歌词")
        self.hide_action = QAction("隐藏歌词")
        self.unlock_action = QAction("解锁悬浮窗")
        import_action = QAction("为当前歌曲导入 LRC")
        settings_action = QAction("设置")
        self.quit_action = QAction("彻底退出 SpotLyrics")
        self.show_action.triggered.connect(self.show_overlay.emit)
        self.hide_action.triggered.connect(self.hide_overlay.emit)
        self.unlock_action.triggered.connect(self.unlock_overlay.emit)
        import_action.triggered.connect(self.import_requested.emit)
        settings_action.triggered.connect(self.settings_requested.emit)
        self.quit_action.triggered.connect(self.quit_requested.emit)
        for action in [
            self.show_action,
            self.hide_action,
            self.unlock_action,
            import_action,
            settings_action,
        ]:
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.quit_action)
        self.setContextMenu(menu)
        self.activated.connect(self._activated)

    def update_state(self, visible: bool, locked: bool) -> None:
        self.show_action.setEnabled(not visible)
        self.hide_action.setEnabled(visible)
        self.unlock_action.setEnabled(locked)

    def _activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.settings_requested.emit()


def choose_lrc(parent: QWidget | None = None) -> Path | None:
    path, _ = QFileDialog.getOpenFileName(parent, "选择同步歌词", "", "LRC 歌词 (*.lrc)")
    return Path(path) if path else None


def show_error(parent: QWidget | None, message: str) -> None:
    QMessageBox.warning(parent, "SpotLyrics", message)
