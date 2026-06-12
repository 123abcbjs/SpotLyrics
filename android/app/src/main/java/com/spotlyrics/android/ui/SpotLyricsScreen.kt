package com.spotlyrics.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Book
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.DisplaySettings
import androidx.compose.material.icons.filled.LibraryMusic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.spotlyrics.android.MainUiState
import com.spotlyrics.android.MainViewModel
import com.spotlyrics.android.core.trackKey
import com.spotlyrics.android.model.LibraryGroup
import com.spotlyrics.android.model.LibraryTrack
import com.spotlyrics.android.model.TranslationAgent
import com.spotlyrics.android.platform.LyricsOverlayService

private enum class Destination(val label: String, val icon: ImageVector) {
    DISPLAY("歌词显示", Icons.Default.DisplaySettings),
    SETTINGS("设置", Icons.Default.Settings),
    LIBRARY("音乐库", Icons.Default.LibraryMusic),
}

@Composable
fun SpotLyricsScreen(
    state: MainUiState,
    viewModel: MainViewModel,
    requestOverlay: () -> Unit,
    requestNotificationAccess: () -> Unit,
    requestNotifications: () -> Unit,
    importLrc: () -> Unit,
) {
    var destination by remember { mutableStateOf(Destination.DISPLAY) }
    var translationEditor by remember { mutableStateOf<String?>(null) }
    var agentEditor by remember { mutableStateOf(false) }
    var libraryConfig by remember { mutableStateOf(false) }
    var batchGroup by remember { mutableStateOf<LibraryGroup?>(null) }
    var agentTrack by remember { mutableStateOf<LibraryTrack?>(null) }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val wide = maxWidth >= 600.dp
        val expandedLayout = maxWidth >= 840.dp
        if (wide) {
            Row(Modifier.fillMaxSize()) {
                NavigationRail {
                    Spacer(Modifier.height(24.dp))
                    Destination.entries.forEach { item ->
                        NavigationRailItem(
                            selected = destination == item,
                            onClick = { destination = item },
                            icon = { Icon(item.icon, item.label) },
                            label = { Text(item.label) },
                        )
                    }
                }
                AppContent(
                    state, viewModel, destination, expandedLayout,
                    requestOverlay, requestNotificationAccess, requestNotifications, importLrc,
                    { translationEditor = it }, { agentEditor = true }, { libraryConfig = true }, { batchGroup = it }, { agentTrack = it },
                    Modifier.weight(1f),
                )
            }
        } else {
            Scaffold(
                bottomBar = {
                    NavigationBar {
                        Destination.entries.forEach { item ->
                            NavigationBarItem(
                                selected = destination == item,
                                onClick = { destination = item },
                                icon = { Icon(item.icon, item.label) },
                                label = { Text(item.label) },
                            )
                        }
                    }
                }
            ) { padding ->
                AppContent(
                    state, viewModel, destination, false,
                    requestOverlay, requestNotificationAccess, requestNotifications, importLrc,
                    { translationEditor = it }, { agentEditor = true }, { libraryConfig = true }, { batchGroup = it }, { agentTrack = it },
                    Modifier.padding(padding),
                )
            }
        }
    }
    translationEditor?.let { source -> TranslationDialog(state, viewModel, source) { translationEditor = null } }
    if (agentEditor) AgentDialog(state, viewModel) { agentEditor = false }
    if (libraryConfig) LibraryConfigDialog(state, viewModel) { libraryConfig = false }
    state.agentPreview?.let { AgentPreviewDialog(it, viewModel) }
    batchGroup?.let { group -> AgentChooserDialog(state.agents, group, { batchGroup = null }, { viewModel.translateGroup(group, it); batchGroup = null }) }
    agentTrack?.let { track -> TrackAgentChooserDialog(state, track, { agentTrack = null }, { viewModel.translateTrack(track, it) }) }
}

@Composable
private fun AppContent(
    state: MainUiState,
    viewModel: MainViewModel,
    destination: Destination,
    expanded: Boolean,
    requestOverlay: () -> Unit,
    requestNotificationAccess: () -> Unit,
    requestNotifications: () -> Unit,
    importLrc: () -> Unit,
    editTranslations: (String) -> Unit,
    editAgent: () -> Unit,
    configureLibrary: () -> Unit,
    translateGroup: (LibraryGroup) -> Unit,
    translateTrack: (LibraryTrack) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier.fillMaxSize()) {
        Header(state, viewModel)
        when (destination) {
            Destination.DISPLAY -> DisplayPage(state, viewModel, requestOverlay, requestNotificationAccess, requestNotifications)
            Destination.SETTINGS -> SettingsPage(state, viewModel, importLrc, editTranslations, editAgent)
            Destination.LIBRARY -> LibraryPage(state, viewModel, expanded, configureLibrary, translateGroup, translateTrack)
        }
    }
}

@Composable
private fun Header(state: MainUiState, viewModel: MainViewModel) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("SpotLyrics", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Spacer(Modifier.weight(1f))
            if (state.busy) CircularProgressIndicator(Modifier.width(24.dp))
        }
        Text(state.runtime.status, color = MaterialTheme.colorScheme.primary)
        if (state.message.isNotBlank()) {
            Card(onClick = viewModel::clearMessage, modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) {
                Text(state.message, Modifier.padding(12.dp))
            }
        }
    }
}

@Composable
private fun DisplayPage(
    state: MainUiState,
    viewModel: MainViewModel,
    requestOverlay: () -> Unit,
    requestNotificationAccess: () -> Unit,
    requestNotifications: () -> Unit,
) {
    LazyColumn(
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SectionTitle("首次使用权限")
            Card(Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth().padding(10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    PermissionButton("悬浮窗", state.permissions.overlay, requestOverlay, Modifier.weight(1f))
                    PermissionButton("媒体访问", state.permissions.notificationAccess, requestNotificationAccess, Modifier.weight(1f))
                    PermissionButton("通知", state.permissions.notifications, requestNotifications, Modifier.weight(1f))
                }
            }
        }
        item {
            SectionTitle("悬浮歌词")
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = { viewModel.serviceAction(LyricsOverlayService.ACTION_START) },
                    modifier = Modifier.weight(1f),
                ) { Text(if (state.runtime.running) "显示" else "启动") }
                Button(
                    onClick = { viewModel.serviceAction(LyricsOverlayService.ACTION_HIDE) },
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.secondary, contentColor = Color.Black),
                ) { Text("隐藏") }
                Button(
                    onClick = { viewModel.serviceAction(LyricsOverlayService.ACTION_UNLOCK) },
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.primary, contentColor = Color.Black),
                ) { Text("解锁") }
                Button(
                    onClick = { viewModel.serviceAction(LyricsOverlayService.ACTION_STOP) },
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
                ) { Text("停止") }
            }
        }
        item {
            SectionTitle("歌词预览")
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.fillMaxWidth().padding(20.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(state.runtime.currentLine.ifBlank { "正在等待 Spotify 播放..." }, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    if (state.runtime.currentTranslation.isNotBlank()) Text(state.runtime.currentTranslation, color = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.height(8.dp))
                    Text(state.runtime.nextLine, color = MaterialTheme.colorScheme.secondary)
                    if (state.runtime.nextTranslation.isNotBlank()) Text(state.runtime.nextTranslation, color = MaterialTheme.colorScheme.secondary)
                }
            }
        }
        item {
            SectionTitle("外观")
            OptionDropdown("歌词颜色", state.settings.colorTheme, listOf("yellow" to "暖黄", "green" to "Spotify 绿", "cyan" to "青蓝", "pink" to "柔粉", "orange" to "活力橙", "purple" to "梦幻紫", "red" to "珊瑚红", "lime" to "荧光绿", "blue" to "亮蓝", "white" to "柔和白", "deep_gold" to "深金", "deep_blue" to "深蓝", "ink_green" to "墨绿", "wine_red" to "酒红", "deep_purple" to "深紫", "copper" to "铜棕"), viewModel::setTheme)
            OptionDropdown("字号", state.settings.fontSize, listOf("extra_small" to "超小", "small" to "小", "comfortable" to "适中", "large" to "大", "extra_large" to "特大", "huge" to "超大"), viewModel::setSize)
            OptionDropdown("字体粗细", state.settings.fontWeight.toString(), listOf("100" to "极细", "300" to "细", "400" to "常规", "500" to "中等", "600" to "半粗", "700" to "粗体", "800" to "特粗", "900" to "黑体")) { viewModel.setFontWeight(it.toInt()) }
            ToggleRow("斜体", state.settings.fontItalic, viewModel::setItalic)
            OptionDropdown("字体", state.settings.fontFamily, listOf("sans" to "无衬线", "serif" to "衬线", "monospace" to "等宽"), viewModel::setFamily)
            OptionDropdown("描边", state.settings.outlineColor, listOf("black" to "黑色", "dark_gray" to "深灰", "white" to "白色", "green" to "绿色", "blue" to "蓝色", "purple" to "紫色", "red" to "红色"), viewModel::setOutline)
            OptionDropdown("描边粗细", state.settings.outlineWidth.toString(), listOf("0" to "关闭", "2" to "细", "4" to "标准", "7" to "粗", "10" to "很粗")) { viewModel.setOutlineWidth(it.toInt()) }
            OptionDropdown("悬浮窗歌词行数", state.settings.overlayLineCount.toString(), listOf("1" to "仅当前歌词", "2" to "当前和下一句")) { viewModel.setLineCount(it.toInt()) }
            ToggleRow("显示歌词翻译", state.settings.showTranslations, viewModel::setShowTranslations)
            Text("悬浮窗宽度：${state.settings.overlayWidthPercent}%")
            Slider(
                value = state.settings.overlayWidthPercent.toFloat(),
                onValueChange = { viewModel.setWidth(it.toInt()) },
                valueRange = 40f..100f,
                steps = 11,
            )
        }
    }
}

@Composable
private fun PermissionButton(title: String, granted: Boolean, action: () -> Unit, modifier: Modifier = Modifier) {
    OutlinedButton(onClick = action, modifier = modifier) {
        Icon(
            if (granted) Icons.Default.CheckCircle else Icons.Default.Warning,
            null,
            tint = if (granted) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error,
        )
        Text(title, Modifier.padding(start = 4.dp), maxLines = 1)
    }
}

@Composable
private fun SettingsPage(
    state: MainUiState,
    viewModel: MainViewModel,
    importLrc: () -> Unit,
    editTranslations: (String) -> Unit,
    editAgent: () -> Unit,
) {
    LazyColumn(contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            SectionTitle("歌词时间微调")
            Text("当前偏移：%+.2f 秒".format(state.settings.lyricsOffsetMs / 1000f))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OffsetButton("-0.25s", -250, viewModel, Modifier.weight(1f))
                OffsetButton("-0.1s", -100, viewModel, Modifier.weight(1f))
            }
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OffsetButton("+0.1s", 100, viewModel, Modifier.weight(1f))
                OffsetButton("+0.25s", 250, viewModel, Modifier.weight(1f))
            }
            OutlinedButton(viewModel::resetOffset, Modifier.fillMaxWidth().padding(top = 8.dp)) { Text("重置时间偏移") }
        }
        item {
            SectionTitle("歌词工具")
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton({ viewModel.setTranslationSource("user") }, Modifier.weight(1f)) { Text(if (state.settings.translationSource == "user") "✓ 用户翻译" else "用户翻译") }
                    OutlinedButton({ viewModel.setTranslationSource("agent") }, Modifier.weight(1f)) { Text(if (state.settings.translationSource == "agent") "✓ 智能体翻译" else "智能体翻译") }
                }
                Button(onClick = importLrc, modifier = Modifier.fillMaxWidth()) { Text("导入当前歌曲 LRC") }
                OutlinedButton(onClick = { editTranslations("user") }, modifier = Modifier.fillMaxWidth()) { Text("编辑用户翻译") }
                OutlinedButton(onClick = { editTranslations("agent") }, modifier = Modifier.fillMaxWidth()) { Text("修改智能体翻译") }
                OutlinedButton(onClick = editAgent, modifier = Modifier.fillMaxWidth()) { Text("智能体翻译与配置") }
            }
        }
        item {
            SectionTitle("Android 行为")
            Text("SpotLyrics 不会在平板重启后自动启动。每次重启后，请打开应用并点击“启动”。")
            Text("锁定悬浮窗后，可通过本页或常驻通知解锁。")
        }
    }
}

@Composable
private fun LibraryPage(
    state: MainUiState,
    viewModel: MainViewModel,
    expanded: Boolean,
    configureLibrary: () -> Unit,
    translateGroup: (LibraryGroup) -> Unit,
    translateTrack: (LibraryTrack) -> Unit,
) {
    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 8.dp)) {
        SectionTitle("Spotify 音乐库")
        Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(configureLibrary, Modifier.weight(1f)) { Text("配置音乐库") }
            OutlinedButton(viewModel::refreshLibrary, Modifier.weight(1f), enabled = !state.busy) { Text("刷新音乐库") }
        }
        state.downloadProgress?.let { progress ->
            Text("批量下载 ${progress.current}/${progress.total}${progress.track.takeIf(String::isNotBlank)?.let { "：$it" }.orEmpty()}")
            LinearProgressIndicator(
                progress = { if (progress.total > 0) progress.current.toFloat() / progress.total else 0f },
                modifier = Modifier.fillMaxWidth(),
            )
            if (progress.running) TextButton(viewModel::cancelDownloads) { Text("取消批量下载") }
        }
        state.agentProgress?.let { progress ->
            Text("批量翻译 ${progress.current}/${progress.total} · 成功 ${progress.success} · 跳过 ${progress.skipped} · 失败 ${progress.failed}")
            LinearProgressIndicator(progress = { if (progress.total > 0) progress.current.toFloat() / progress.total else 0f }, modifier = Modifier.fillMaxWidth())
            if (progress.running) TextButton(viewModel::cancelAgentTranslation) { Text("取消批量翻译") }
        }
        HorizontalDivider()
        if (expanded) {
            Row(Modifier.fillMaxSize().padding(top = 8.dp)) {
                GroupList(state.groups, state.selectedGroup, viewModel::selectGroup, Modifier.weight(0.38f).fillMaxHeight())
                TrackList(state.selectedGroup, state.downloadedTracks, state.translationStatuses, viewModel, translateGroup, translateTrack, Modifier.weight(0.62f).fillMaxHeight())
            }
        } else if (state.selectedGroup == null) {
            GroupList(state.groups, null, viewModel::selectGroup, Modifier.fillMaxSize())
        } else {
            Column(Modifier.fillMaxSize()) {
                TextButton({ viewModel.selectGroup(null) }) { Text("← 返回音乐库") }
                TrackList(state.selectedGroup, state.downloadedTracks, state.translationStatuses, viewModel, translateGroup, translateTrack, Modifier.fillMaxSize())
            }
        }
    }
}

@Composable
private fun LibraryConfigDialog(state: MainUiState, viewModel: MainViewModel, close: () -> Unit) {
    var clientId by remember(state.settings.spotifyClientId) { mutableStateOf(state.settings.spotifyClientId) }
    val uriHandler = LocalUriHandler.current
    AlertDialog(
        onDismissRequest = close,
        title = { Text("配置 Spotify 音乐库") },
        text = {
            LazyColumn(
                Modifier.fillMaxWidth().height(460.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                item {
                    Text("获取 Client ID 教程", fontWeight = FontWeight.Bold)
                    Text("1. 打开 Spotify Developer Dashboard，并登录 Spotify。")
                    Text("2. 创建应用，勾选 Web API。")
                    Text("3. 在 Redirect URI 中添加：http://127.0.0.1:43821/callback")
                    Text("4. 复制公开的 Client ID，粘贴到下方并保存。")
                    Text("5. 点击“登录 Spotify”完成授权。Client ID 不是密码，也不是 Client Secret。")
                }
                item {
                    OutlinedButton(
                        onClick = { uriHandler.openUri("https://developer.spotify.com/dashboard") },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("打开 Spotify Developer Dashboard") }
                }
                item {
                    OutlinedTextField(
                        value = clientId,
                        onValueChange = { clientId = it },
                        label = { Text("Spotify Client ID") },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                    )
                }
                item {
                    Button(
                        onClick = { viewModel.saveClientId(clientId) },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("保存 Client ID") }
                }
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(viewModel::loginSpotify, Modifier.weight(1f), enabled = !state.busy) {
                            Text("登录 Spotify")
                        }
                        OutlinedButton(viewModel::logoutSpotify, Modifier.weight(1f)) {
                            Text("退出登录")
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(close) { Text("关闭") } },
    )
}

@Composable
private fun GroupList(groups: List<LibraryGroup>, selected: LibraryGroup?, onSelect: (LibraryGroup) -> Unit, modifier: Modifier) {
    LazyColumn(modifier, contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(groups, key = { "${it.kind}:${it.spotifyId}" }) { group ->
            Card(onClick = { onSelect(group) }, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Book, null)
                    Column(Modifier.weight(1f).padding(start = 12.dp)) {
                        Text(group.name, fontWeight = if (selected == group) FontWeight.Bold else FontWeight.Normal)
                        Text("${kindName(group.kind)} · ${group.tracks.size} 首", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@Composable
private fun TrackList(group: LibraryGroup?, downloadedTracks: Set<String>, translationStatuses: Map<String, String>, viewModel: MainViewModel, translateGroup: (LibraryGroup) -> Unit, translateTrack: (LibraryTrack) -> Unit, modifier: Modifier) {
    if (group == null) {
        Box(modifier, contentAlignment = Alignment.Center) { Text("请选择歌单、专辑或喜欢的歌曲") }
        return
    }
    val allDownloaded = group.tracks.isNotEmpty() && group.tracks.all { trackKey(it.asTrackInfo()) in downloadedTracks }
    LazyColumn(modifier, contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(group.name, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                OutlinedButton({ translateGroup(group) }) { Text("智能体翻译全部") }
                Spacer(Modifier.width(6.dp))
                DownloadButton(allDownloaded, { viewModel.downloadGroup(group) }, if (allDownloaded) "已全部下载" else "全部下载")
            }
        }
        items(group.tracks, key = { "${it.spotifyId}:${it.title}:${it.artist}" }) { track ->
            TrackCard(track, trackKey(track.asTrackInfo()) in downloadedTracks, translationStatuses[trackKey(track.asTrackInfo())] ?: "无翻译", { viewModel.downloadTrack(track) }, { translateTrack(track) })
        }
    }
}

@Composable
private fun TrackCard(track: LibraryTrack, downloaded: Boolean, translationStatus: String, download: () -> Unit, translate: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(track.title, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("${track.artist} · ${track.album}", style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            OutlinedButton(translate) { Text(translationStatus) }
            DownloadButton(downloaded, download, if (downloaded) "已下载" else "下载歌词")
        }
    }
}

@Composable
private fun DownloadButton(downloaded: Boolean, onClick: () -> Unit, label: String) {
    Button(
        onClick = onClick,
        colors = ButtonDefaults.buttonColors(
            containerColor = if (downloaded) Color(0xFF666B70) else Color(0xFF1DB954),
            contentColor = Color.White,
        ),
    ) { Text(label) }
}

@Composable
private fun OptionDropdown(label: String, value: String, options: List<Pair<String, String>>, onSelect: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Box {
            OutlinedButton({ expanded = true }) { Text(options.firstOrNull { it.first == value }?.second ?: value) }
            DropdownMenu(expanded, onDismissRequest = { expanded = false }) {
                options.forEach { option ->
                    DropdownMenuItem(
                        text = { Text(option.second) },
                        onClick = { expanded = false; onSelect(option.first) },
                    )
                }
            }
        }
    }
}

@Composable
private fun ToggleRow(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked, onChange)
    }
}

@Composable
private fun SectionTitle(text: String) {
    Text(text, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, modifier = Modifier.padding(vertical = 6.dp))
}

@Composable
private fun OffsetButton(label: String, delta: Int, viewModel: MainViewModel, modifier: Modifier = Modifier) {
    OutlinedButton(
        onClick = { viewModel.changeOffset(delta) },
        modifier = modifier,
        contentPadding = PaddingValues(horizontal = 4.dp, vertical = 8.dp),
    ) { Text(label, maxLines = 1) }
}

@Composable
private fun TranslationDialog(state: MainUiState, viewModel: MainViewModel, source: String, close: () -> Unit) {
    val translations = remember { mutableStateMapOf<Long, String>() }
    LaunchedEffect(state.runtime.track, source) {
        translations.clear()
        translations.putAll(viewModel.translationsForCurrent(source))
    }
    AlertDialog(
        onDismissRequest = close,
        title = { Text("${if (source == "agent") "智能体" else "用户"}翻译：${state.runtime.track.displayName}") },
        text = {
            LazyColumn(Modifier.fillMaxWidth().height(420.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(state.runtime.lyrics.lines, key = { it.timeMs }) { line ->
                    Column {
                        Text(line.text, fontWeight = FontWeight.Bold)
                        OutlinedTextField(
                            value = translations[line.timeMs].orEmpty(),
                            onValueChange = { translations[line.timeMs] = it },
                            label = { Text(if (source == "agent") "智能体翻译" else "用户翻译") },
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }
            }
        },
        confirmButton = { Button({ viewModel.saveTranslations(translations, source); close() }) { Text("保存") } },
        dismissButton = { TextButton(close) { Text("取消") } },
    )
}

@Composable
private fun AgentDialog(state: MainUiState, viewModel: MainViewModel, close: () -> Unit) {
    var baseUrl by remember(state.provider.baseUrl) { mutableStateOf(state.provider.baseUrl) }
    var model by remember(state.provider.model) { mutableStateOf(state.provider.model) }
    var apiKey by remember { mutableStateOf("") }
    var editingProvider by remember(state.provider.baseUrl, state.provider.model) { mutableStateOf(state.provider.baseUrl.isBlank() || state.provider.model.isBlank()) }
    var editingId by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    var description by remember { mutableStateOf("") }
    var prompt by remember { mutableStateOf("") }
    var useGlobal by remember { mutableStateOf(true) }
    var customBaseUrl by remember { mutableStateOf("") }
    var customModel by remember { mutableStateOf("") }
    var customApiKey by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = close,
        title = { Text("智能体翻译配置") },
        text = {
            LazyColumn(Modifier.fillMaxWidth().height(520.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                item {
                    Text("全局模型配置", fontWeight = FontWeight.Bold)
                    if (editingProvider) {
                        OutlinedTextField(baseUrl, { baseUrl = it }, label = { Text("Base URL") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(model, { model = it }, label = { Text("模型名称") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(apiKey, { apiKey = it }, label = { Text("API Key（留空则保留已保存密钥）") }, modifier = Modifier.fillMaxWidth())
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button({
                                viewModel.saveProvider(baseUrl, model, apiKey)
                                apiKey = ""
                                editingProvider = false
                            }, enabled = baseUrl.isNotBlank() && model.isNotBlank()) { Text("保存并收起") }
                            OutlinedButton({ viewModel.testProvider(baseUrl, model, apiKey) }, enabled = !state.agentBusy) { Text("测试连接") }
                        }
                    } else {
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(12.dp)) {
                                Text("Base URL：${state.provider.baseUrl}")
                                Text("模型：${state.provider.model}")
                                Text("API Key：已加密保存", color = MaterialTheme.colorScheme.primary)
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton({ editingProvider = true }) { Text("修改配置") }
                            Button({ viewModel.testProvider("", "", "") }, enabled = !state.agentBusy) { Text("测试已保存配置") }
                        }
                    }
                }
                item {
                    if (state.agentStatus.isNotBlank()) {
                        Card(Modifier.fillMaxWidth()) {
                            Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                if (state.agentBusy) CircularProgressIndicator(Modifier.width(22.dp))
                                Text(state.agentStatus, Modifier.padding(start = if (state.agentBusy) 10.dp else 0.dp))
                            }
                        }
                    }
                }
                item { HorizontalDivider(); Text("选择智能体翻译当前歌曲", fontWeight = FontWeight.Bold) }
                items(state.agents, key = { it.agentId }) { agent ->
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(10.dp)) {
                            Text(agent.name, fontWeight = FontWeight.Bold)
                            Text(agent.description, style = MaterialTheme.typography.bodySmall)
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                Button({ viewModel.translateCurrent(agent) }, enabled = !state.agentBusy) { Text("翻译当前歌曲") }
                                if (!agent.builtin) {
                                    OutlinedButton({
                                        editingId = agent.agentId; name = agent.name; description = agent.description; prompt = agent.systemPrompt
                                        useGlobal = agent.useGlobalProvider; customBaseUrl = agent.baseUrl; customModel = agent.model
                                    }) { Text("编辑") }
                                    TextButton({ viewModel.deleteAgent(agent.agentId) }) { Text("删除") }
                                }
                            }
                        }
                    }
                }
                item {
                    HorizontalDivider()
                    Text(if (editingId.isBlank()) "新增自定义智能体" else "编辑自定义智能体", fontWeight = FontWeight.Bold)
                    OutlinedTextField(name, { name = it }, label = { Text("名称") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(description, { description = it }, label = { Text("描述") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(prompt, { prompt = it }, label = { Text("系统提示词") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(useGlobal, { useGlobal = it })
                        Text("使用全局模型配置")
                    }
                    if (!useGlobal) {
                        OutlinedTextField(customBaseUrl, { customBaseUrl = it }, label = { Text("Base URL") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(customModel, { customModel = it }, label = { Text("模型名称") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(customApiKey, { customApiKey = it }, label = { Text("API Key") }, modifier = Modifier.fillMaxWidth())
                    }
                    Button({
                        viewModel.saveCustomAgent(TranslationAgent(editingId, name, description, prompt, false, useGlobal, customBaseUrl, customModel), customApiKey)
                        editingId = ""; name = ""; description = ""; prompt = ""; customBaseUrl = ""; customModel = ""; customApiKey = ""; useGlobal = true
                    }, enabled = name.isNotBlank() && prompt.isNotBlank()) { Text("保存自定义智能体") }
                }
            }
        },
        confirmButton = { TextButton(close) { Text("关闭") } },
    )
}

@Composable
private fun AgentPreviewDialog(preview: com.spotlyrics.android.model.AgentTranslationPreview, viewModel: MainViewModel) {
    val translations = remember(preview) { mutableStateMapOf<Long, String>().apply { putAll(preview.translations) } }
    AlertDialog(
        onDismissRequest = viewModel::discardAgentPreview,
        title = { Text("预览“${preview.agentName}”翻译") },
        text = {
            LazyColumn(Modifier.fillMaxWidth().height(460.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(preview.lines, key = { it.timeMs }) { line ->
                    Column {
                        Text(line.text, fontWeight = FontWeight.Bold)
                        OutlinedTextField(translations[line.timeMs].orEmpty(), { translations[line.timeMs] = it }, modifier = Modifier.fillMaxWidth())
                    }
                }
            }
        },
        confirmButton = { Button({ viewModel.saveAgentPreview(translations) }) { Text("确认并保存") } },
        dismissButton = { TextButton(viewModel::discardAgentPreview) { Text("放弃") } },
    )
}

@Composable
private fun AgentChooserDialog(agents: List<TranslationAgent>, group: LibraryGroup, close: () -> Unit, select: (TranslationAgent) -> Unit) {
    AlertDialog(
        onDismissRequest = close,
        title = { Text("为“${group.name}”选择翻译智能体") },
        text = {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item { Text("仅翻译已有本地歌词、没有智能体译文且包含非中文歌词的歌曲。") }
                items(agents, key = { it.agentId }) { agent ->
                    Card(onClick = { select(agent) }, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp)) {
                            Text(agent.name, fontWeight = FontWeight.Bold)
                            Text(agent.description, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(close) { Text("取消") } },
    )
}

@Composable
private fun TrackAgentChooserDialog(state: MainUiState, track: LibraryTrack, close: () -> Unit, select: (TranslationAgent) -> Unit) {
    AlertDialog(
        onDismissRequest = close,
        title = { Text("翻译：${track.title}") },
        text = {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item { Text("请选择翻译智能体。翻译完成后会先进入逐句预览。") }
                if (state.agentStatus.isNotBlank()) {
                    item {
                        Card(Modifier.fillMaxWidth()) {
                            Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                if (state.agentBusy) CircularProgressIndicator(Modifier.width(22.dp))
                                Text(state.agentStatus, Modifier.padding(start = if (state.agentBusy) 10.dp else 0.dp))
                            }
                        }
                    }
                }
                items(state.agents, key = { it.agentId }) { agent ->
                    Card(onClick = { if (!state.agentBusy) select(agent) }, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp)) {
                            Text(agent.name, fontWeight = FontWeight.Bold)
                            Text(agent.description, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(close) { Text("取消") } },
    )
}

private fun kindName(kind: String) = when (kind) {
    "liked" -> "喜欢的歌曲"
    "playlist" -> "歌单"
    "album" -> "收藏专辑"
    else -> kind
}
