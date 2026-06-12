import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QSystemTrayIcon, QWidget

from spotlyrics.agent_translation import BUILTIN_AGENTS, ModelProviderConfig
from spotlyrics.models import LibraryGroup, LibraryTrack, LyricsLine
from spotlyrics.ui import (
    AgentTranslationDialog,
    COLOR_THEMES,
    FONT_FAMILIES,
    FONT_SIZES,
    OUTLINE_COLORS,
    OVERLAY_WIDTHS,
    ControlCenter,
    OverlayWindow,
    TranslationDialog,
    TrayIcon,
)


def app():
    return QApplication.instance() or QApplication([])


def test_overlay_keeps_fixed_height_when_controls_are_shown():
    app()
    overlay = OverlayWindow()
    initial_height = overlay.height()
    overlay.controls.show()
    assert overlay.height() == initial_height


def test_overlay_controls_use_readable_text_and_high_contrast():
    app()
    overlay = OverlayWindow()
    labels = [button.text() for button in overlay.controls.findChildren(QPushButton)]
    assert labels == ["上一首", "播放暂停", "下一首", "设置", "锁定"]
    assert "background-color: transparent" in overlay.styleSheet()
    assert "min-width: 52px" in overlay.styleSheet()


def test_control_center_updates_status(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.set_status("Song - Artist", "同步歌词已加载")
    assert "Song - Artist" in center.status_label.text()
    assert "同步歌词已加载" in center.status_label.text()


def test_overlay_supports_high_contrast_color_themes():
    app()
    overlay = OverlayWindow()
    for key, (_, current, following) in COLOR_THEMES.items():
        overlay.set_color_theme(key)
        assert current in overlay.styleSheet()
        assert following in overlay.styleSheet()
    for key in ("deep_gold", "deep_blue", "ink_green", "wine_red", "deep_purple", "copper"):
        assert key in COLOR_THEMES


def test_control_center_selects_color_theme(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.set_color_theme("cyan")
    assert center.color_combo.currentData() == "cyan"


def test_control_center_displays_and_emits_lyrics_offset(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    settings_buttons = [
        button.text() for button in center.pages.widget(1).findChildren(QPushButton)
    ]
    assert "+0.00" not in settings_buttons
    assert ["-0.25 秒", "-0.1 秒", "重置", "+0.1 秒", "+0.25 秒"] == [
        text for text in settings_buttons
        if text in {"-0.25 秒", "-0.1 秒", "重置", "+0.1 秒", "+0.25 秒"}
    ]
    changes = []
    center.offset_change_requested.connect(changes.append)
    center.offset_change_requested.emit(100)
    assert changes == [100]


def test_overlay_and_control_center_support_font_sizes(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.set_font_size("extra_large")
    assert f"font-size: {FONT_SIZES['extra_large'][1]}px" in overlay.styleSheet()
    center = ControlCenter(tmp_path)
    center.set_font_size("large")
    assert center.size_combo.currentData() == "large"
    assert [center.size_combo.itemText(index) for index in range(center.size_combo.count())] == [
        "适中",
        "大",
        "特大",
        "超大",
        "巨幅",
    ]
    assert FONT_SIZES["comfortable"][1] == 28
    assert FONT_SIZES["large"][1] >= 34


def test_overlay_and_control_center_support_font_families_and_styles(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.set_font_family("georgia")
    overlay.set_font_bold(False)
    overlay.set_font_italic(True)
    assert FONT_FAMILIES["georgia"][1] in overlay.styleSheet()
    assert "font-weight: 400" in overlay.styleSheet()
    assert "font-style: italic" in overlay.styleSheet()
    center = ControlCenter(tmp_path)
    center.set_font_family("times_new_roman")
    assert center.family_combo.currentData() == "times_new_roman"


def test_control_center_bold_and_italic_buttons_emit_changes(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    bold = []
    italic = []
    center.font_bold_changed.connect(bold.append)
    center.font_italic_changed.connect(italic.append)
    center.bold_button.click()
    center.italic_button.click()
    assert bold == [True]
    assert italic == [True]


def test_control_center_uses_three_bottom_navigation_pages(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    assert [button.text() for button in center.nav_buttons] == ["歌词显示", "设置", "音乐库"]
    assert center.pages.count() == 3
    center.nav_buttons[2].click()
    assert center.pages.currentIndex() == 2


def test_overlay_visibility_controls_are_on_lyrics_display_page(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    first_page_buttons = [
        button.text() for button in center.pages.widget(0).findChildren(QPushButton)
    ]
    settings_buttons = [
        button.text() for button in center.pages.widget(1).findChildren(QPushButton)
    ]
    assert "显示桌面歌词" in first_page_buttons
    assert "隐藏桌面歌词" in first_page_buttons
    assert "解锁悬浮窗" in first_page_buttons
    assert "显示桌面歌词" not in settings_buttons
    assert "智能体翻译当前歌曲" in settings_buttons
    show_button = next(
        button for button in center.pages.widget(0).findChildren(QPushButton)
        if button.text() == "显示桌面歌词"
    )
    show_button.click()
    assert show_button.property("feedback") is True
    assert "已显示" in show_button.text()


def test_agent_translation_dialog_displays_provider_and_builtin_agent_cards():
    app()
    dialog = AgentTranslationDialog()
    provider = ModelProviderConfig("https://example.com/v1", "model", "secret")
    dialog.set_data(provider, BUILTIN_AGENTS)
    assert dialog.provider_config() == provider
    assert dialog.agent_list.count() == 4
    captured = []
    dialog.translate_requested.connect(captured.append)
    card = dialog.agent_list.itemWidget(dialog.agent_list.item(0))
    next(button for button in card.findChildren(QPushButton) if "使用此智能体" in button.text()).click()
    assert captured == [BUILTIN_AGENTS[0]]
    dialog.set_task_busy(True, "处理中")
    assert not dialog.test_provider_button.isEnabled()
    assert "处理中" in dialog.status_label.text()
    dialog.set_task_busy(False)
    assert dialog.test_provider_button.isEnabled()


def test_settings_page_groups_translation_tools_and_startup_option(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.set_startup_enabled(True)
    assert center.startup_checkbox.isChecked()
    tools_card = center.pages.widget(1).findChild(QWidget, "settingsToolsCard")
    assert [button.text() for button in tools_card.findChildren(QPushButton)] == [
        "逐句编辑当前歌曲翻译", "修改用户翻译", "修改智能体翻译",
        "智能体翻译当前歌曲", "为当前歌曲导入 LRC"
    ]
    center.set_translation_edit_available(True, False)
    assert center.edit_user_translation_button.isEnabled()
    assert not center.edit_agent_translation_button.isEnabled()
    center.set_translation_sources(True, False, "user")
    assert center.user_translation_button.isEnabled()
    assert center.user_translation_button.isChecked()
    assert not center.agent_translation_button.isEnabled()


def test_overlay_supports_outline_colors(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.set_outline_color("purple")
    assert overlay.current_label.graphicsEffect().color().name().upper() == OUTLINE_COLORS["purple"][1]
    center = ControlCenter(tmp_path)
    center.set_outline_color("blue")
    assert center.outline_combo.currentData() == "blue"


def test_overlay_supports_outline_width(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.set_outline_width(7)
    assert overlay.current_label.graphicsEffect().blurRadius() == 7
    center = ControlCenter(tmp_path)
    center.set_outline_width(7)
    assert center.outline_width_combo.currentData() == 7


def test_overlay_switches_between_two_and_four_line_modes():
    app()
    overlay = OverlayWindow()
    overlay.set_lyrics("Hello", "World")
    assert not overlay.current_translation_label.isVisible()
    assert overlay.height() == 165
    overlay.show()
    overlay.set_translated_lyrics("Hello", "你好", "World", "世界", True)
    assert overlay.current_translation_label.isVisible()
    assert overlay.current_translation_label.text() == "你好"
    assert overlay.next_translation_label.text() == "世界"
    assert overlay.height() == 220


def test_overlay_can_hide_translations_and_show_one_lyric_line(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.show()
    overlay.set_translated_lyrics("Hello", "你好", "World", "世界", True)
    overlay.set_show_translations(False)
    assert not overlay.current_translation_label.isVisible()
    overlay.set_show_translations(True)
    assert overlay.current_translation_label.isVisible()
    overlay.set_line_count(1)
    assert not overlay.next_label.isVisible()
    assert not overlay.next_translation_label.isVisible()

    center = ControlCenter(tmp_path)
    center.set_show_translations(False)
    center.set_overlay_line_count(1)
    assert not center.show_translations_checkbox.isChecked()
    assert center.line_count_combo.currentData() == 1


def test_overlay_width_is_adjustable_and_long_lyrics_wrap(tmp_path):
    app()
    overlay = OverlayWindow()
    overlay.set_overlay_width(520)
    short_height = overlay.height()
    overlay.set_lyrics("This is a very long lyric line " * 10, "Next line")
    assert overlay.width() == 520
    assert overlay.current_label.wordWrap()
    assert overlay.height() > short_height
    center = ControlCenter(tmp_path)
    center.set_overlay_width(1000)
    assert center.width_combo.currentData() == 1000
    assert 1000 in OVERLAY_WIDTHS


def test_translation_dialog_collects_user_translations():
    app()
    dialog = TranslationDialog()
    lines = (LyricsLine(1000, "Hello"), LyricsLine(2000, "World"))
    dialog.set_song("Song - Artist", lines, {1000: "你好"})
    assert dialog.table.item(0, 1).text() == "你好"
    dialog.table.item(1, 1).setText("世界")
    captured = []
    dialog.save_requested.connect(captured.append)
    dialog._save()
    assert captured == [{1000: "你好", 2000: "世界"}]


def test_translation_dialog_agent_preview_requires_confirm_signal():
    app()
    dialog = TranslationDialog()
    lines = (LyricsLine(1000, "Hello"), LyricsLine(2000, "World"))
    dialog.set_agent_preview("Song - Artist", lines, {1000: "你好", 2000: "世界"})
    captured = []
    dialog.agent_save_requested.connect(captured.append)
    dialog._save()
    assert captured == [{1000: "你好", 2000: "世界"}]
    assert "确认并保存" in dialog.save_button.text()


def test_tray_single_and_double_click_request_control_center():
    app()
    tray = TrayIcon()
    requested = []
    tray.settings_requested.connect(lambda: requested.append(True))
    tray._activated(QSystemTrayIcon.ActivationReason.Trigger)
    tray._activated(QSystemTrayIcon.ActivationReason.DoubleClick)
    assert requested == [True, True]


def test_library_page_displays_groups_and_emits_download(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    track = LibraryTrack("1", "Song", "Artist", "Album", 123000)
    group = LibraryGroup("liked", "喜欢的歌曲", "liked", (track,))
    center.library_widget.set_groups((group,))
    assert center.library_widget.library_pages.currentIndex() == 0
    center.library_widget.show_group(group)
    assert center.library_widget.library_pages.currentIndex() == 1
    assert center.library_widget.track_list.count() == 1
    assert center.library_widget.translate_all_button.isEnabled()
    requested = []
    center.library_widget.track_download_requested.connect(requested.append)
    center.library_widget.track_download_requested.emit(track)
    assert requested == [track]
    center.library_widget.update_track_status(track, "下载成功")
    status, translate = center.library_widget.track_cards[center.library_widget._key(track)]
    assert status.text() == "下载成功"
    assert translate.isEnabled()
    center.library_widget.show_home()
    assert center.library_widget.library_pages.currentIndex() == 0


def test_library_track_translation_requires_cached_lyrics_and_emits(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    track = LibraryTrack("1", "Song", "Artist", "Album", 123000)
    group = LibraryGroup("liked", "喜欢的歌曲", "liked", (track,))
    center.library_widget.show_group(group)
    _, translate = center.library_widget.track_cards[center.library_widget._key(track)]
    assert translate.isEnabled()
    assert translate.text() == "无翻译"
    center.library_widget.update_translation_status(track, "部分翻译")
    assert translate.text() == "部分翻译"
    center.library_widget.update_translation_status(track, "可用翻译")
    assert translate.text() == "可用翻译"
    requested = []
    center.library_widget.track_translation_requested.connect(requested.append)
    translate.click()
    assert requested == [track]


def test_library_home_groups_playlists_albums_and_liked_tracks(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    groups = (
        LibraryGroup("liked", "喜欢的歌曲", "liked", ()),
        LibraryGroup("playlist", "我的歌单", "playlist", ()),
        LibraryGroup("album", "收藏专辑", "album", ()),
    )
    center.library_widget.set_groups(groups)
    texts = [center.library_widget.group_list.item(row).text() for row in range(center.library_widget.group_list.count())]
    assert "喜欢的歌曲" in texts
    assert "你的歌单" in texts
    assert "收藏专辑" in texts
    assert any("我的歌单" in text for text in texts)
    assert "#111111" in center.library_widget.findChild(QLabel, "libraryHomeTitle").styleSheet()
    assert "#333333" in center.library_widget.findChild(QLabel, "libraryHomeDescription").styleSheet()
    assert "QWidget#libraryHome" in center.library_widget.styleSheet()
    assert "palette(window)" in center.library_widget.styleSheet()
    assert "#DCE6EA" in center.library_widget.group_list.styleSheet()
    assert "#172126" in center.library_widget.group_list.styleSheet()


def test_library_download_progress_shows_count_and_percent(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.library_widget.set_download_progress(3, 10, "正在下载")
    assert center.library_widget.progress.value() == 3
    assert center.library_widget.progress.maximum() == 10
    assert "3/10" in center.library_widget.progress.format()


def test_library_batch_agent_translation_controls_emit_and_show_progress(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    track = LibraryTrack("1", "Song", "Artist", "Album", 123000)
    group = LibraryGroup("liked", "喜欢的歌曲", "liked", (track,))
    center.library_widget.show_group(group)
    groups = []
    stopped = []
    center.library_widget.group_agent_translation_requested.connect(groups.append)
    center.library_widget.stop_agent_translation_requested.connect(lambda: stopped.append(True))
    center.library_widget.translate_all_button.click()
    assert groups == [group]
    center.library_widget.set_agent_translation_progress(2, 5, "正在翻译", True)
    assert not center.library_widget.stop_translation_button.isHidden()
    assert center.library_widget.progress.value() == 2
    center.library_widget.stop_translation_button.click()
    assert stopped == [True]


def test_library_login_auto_saves_client_id(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.library_widget.client_id_edit.setText("client-id")
    events = []
    center.library_widget.client_id_saved.connect(lambda value: events.append(("save", value)))
    center.library_widget.login_requested.connect(lambda: events.append(("login", "")))
    center.library_widget._login()
    assert events == [("save", "client-id"), ("login", "")]


def test_library_login_busy_state_is_visible(tmp_path):
    app()
    center = ControlCenter(tmp_path)
    center.library_widget.set_login_busy(True)
    assert "取消" in center.library_widget.login_button.text()
    assert not center.library_widget.save_client_id_button.isEnabled()


def test_tray_has_explicit_full_exit_action():
    app()
    tray = TrayIcon()
    assert "彻底退出" in tray.quit_action.text()
