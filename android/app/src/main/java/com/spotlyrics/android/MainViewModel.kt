package com.spotlyrics.android

import android.Manifest
import android.app.Application
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.workDataOf
import com.spotlyrics.android.data.AppSettings
import com.spotlyrics.android.core.trackKey
import com.spotlyrics.android.model.LibraryGroup
import com.spotlyrics.android.model.LibraryTrack
import com.spotlyrics.android.model.AgentTranslationPreview
import com.spotlyrics.android.model.ModelProviderConfig
import com.spotlyrics.android.model.RuntimeState
import com.spotlyrics.android.model.TranslationAgent
import com.spotlyrics.android.platform.LyricsOverlayService
import com.spotlyrics.android.worker.BatchLyricsWorker
import com.spotlyrics.android.worker.BatchAgentTranslationWorker
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.launch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class PermissionState(
    val overlay: Boolean = false,
    val notificationAccess: Boolean = false,
    val notifications: Boolean = false,
)

data class MainUiState(
    val settings: AppSettings = AppSettings(),
    val runtime: RuntimeState = RuntimeState(),
    val permissions: PermissionState = PermissionState(),
    val groups: List<LibraryGroup> = emptyList(),
    val selectedGroup: LibraryGroup? = null,
    val message: String = "",
    val busy: Boolean = false,
    val downloadProgress: DownloadProgress? = null,
    val downloadedTracks: Set<String> = emptySet(),
    val agents: List<TranslationAgent> = emptyList(),
    val provider: ModelProviderConfig = ModelProviderConfig(),
    val agentPreview: AgentTranslationPreview? = null,
    val translationStatuses: Map<String, String> = emptyMap(),
    val agentProgress: AgentProgress? = null,
    val agentStatus: String = "",
    val agentBusy: Boolean = false,
)

data class DownloadProgress(val current: Int, val total: Int, val track: String, val running: Boolean)
data class AgentProgress(val current: Int, val total: Int, val success: Int, val skipped: Int, val failed: Int, val track: String, val running: Boolean)
private data class AgentUiState(
    val agents: List<TranslationAgent>,
    val provider: ModelProviderConfig,
    val preview: AgentTranslationPreview? = null,
    val statuses: Map<String, String> = emptyMap(),
    val progress: AgentProgress? = null,
    val status: String = "",
    val busy: Boolean = false,
)

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as SpotLyricsApp
    private val permissions = MutableStateFlow(PermissionState())
    private val groups = MutableStateFlow(app.libraryRepository.loadCache())
    private val selectedGroup = MutableStateFlow<LibraryGroup?>(null)
    private val message = MutableStateFlow("")
    private val busy = MutableStateFlow(false)
    private val downloadProgress = MutableStateFlow<DownloadProgress?>(null)
    private val downloadedTracks = MutableStateFlow(cachedTrackKeys(groups.value))
    private val agentUi = MutableStateFlow(agentUiState())
    private var downloadObserver: Job? = null
    private var agentObserver: Job? = null

    private val coreState = combine(
        app.settingsRepository.settings,
        app.runtimeState,
        permissions,
        groups,
        selectedGroup,
    ) { settings, runtime, permissionState, libraryGroups, selected ->
        MainUiState(settings, runtime, permissionState, libraryGroups, selected)
    }

    private val visibleState = combine(coreState, message, busy, downloadProgress, downloadedTracks) { core, text, isBusy, progress, cached ->
        core.copy(message = text, busy = isBusy, downloadProgress = progress, downloadedTracks = cached)
    }

    val uiState = combine(visibleState, agentUi) { core, agent ->
        core.copy(
            agents = agent.agents, provider = agent.provider, agentPreview = agent.preview,
            translationStatuses = agent.statuses, agentProgress = agent.progress,
            agentStatus = agent.status, agentBusy = agent.busy,
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), MainUiState())

    fun refreshPermissions() {
        val context = getApplication<Application>()
        permissions.value = PermissionState(
            overlay = Settings.canDrawOverlays(context),
            notificationAccess = NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.packageName),
            notifications = Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED,
        )
    }

    fun serviceAction(action: String) {
        if (action == LyricsOverlayService.ACTION_START && (!permissions.value.overlay || !permissions.value.notificationAccess)) {
            message.value = "请先授予悬浮窗和通知访问权限。"
            return
        }
        if (action != LyricsOverlayService.ACTION_START && !uiState.value.runtime.running) {
            message.value = "悬浮歌词尚未启动。"
            return
        }
        LyricsOverlayService.command(getApplication(), action)
    }

    fun setTheme(value: String) = viewModelScope.launch { app.settingsRepository.setAppearance(theme = value) }
    fun setSize(value: String) = viewModelScope.launch { app.settingsRepository.setAppearance(size = value) }
    fun setFamily(value: String) = viewModelScope.launch { app.settingsRepository.setAppearance(family = value) }
    fun setBold(value: Boolean) = viewModelScope.launch { app.settingsRepository.setAppearance(bold = value) }
    fun setFontWeight(value: Int) = viewModelScope.launch { app.settingsRepository.setAppearance(fontWeight = value) }
    fun setItalic(value: Boolean) = viewModelScope.launch { app.settingsRepository.setAppearance(italic = value) }
    fun setOutline(value: String) = viewModelScope.launch { app.settingsRepository.setAppearance(outline = value) }
    fun setOutlineWidth(value: Int) = viewModelScope.launch { app.settingsRepository.setAppearance(outlineWidth = value) }
    fun setWidth(value: Int) = viewModelScope.launch { app.settingsRepository.setAppearance(widthPercent = value) }
    fun setLineCount(value: Int) = viewModelScope.launch { app.settingsRepository.setAppearance(lineCount = value) }
    fun setShowTranslations(value: Boolean) = viewModelScope.launch { app.settingsRepository.setAppearance(showTranslations = value) }
    fun setTranslationSource(value: String) = viewModelScope.launch {
        val track = uiState.value.runtime.track
        val available = app.translationRepository.availableSources(track)
        if ((value == "user" && !available.first) || (value == "agent" && !available.second)) {
            message.value = "当前歌曲没有可用的${if (value == "agent") "智能体" else "用户"}翻译。"
        } else {
            app.settingsRepository.setTranslationSource(value)
            message.value = "已切换为${if (value == "agent") "智能体" else "用户"}翻译。"
        }
    }
    fun changeOffset(delta: Int) = viewModelScope.launch { app.settingsRepository.setOffset(uiState.value.settings.lyricsOffsetMs + delta) }
    fun resetOffset() = viewModelScope.launch { app.settingsRepository.setOffset(0) }
    fun saveProvider(baseUrl: String, model: String, apiKey: String) {
        app.agentConfigRepository.saveGlobalProvider(ModelProviderConfig(baseUrl, model, apiKey))
        refreshAgentUi()
        message.value = "模型配置已保存，API Key 已加密。"
        agentUi.value = agentUi.value.copy(status = "模型配置已保存，API Key 已使用 Android Keystore 加密。")
    }

    fun testProvider(baseUrl: String, model: String, apiKey: String) = agentTask("正在测试模型连接...") {
        val saved = app.agentConfigRepository.globalProvider()
        val config = ModelProviderConfig(baseUrl.ifBlank { saved.baseUrl }, model.ifBlank { saved.model }, apiKey.ifBlank { saved.apiKey })
        withContext(Dispatchers.IO) { app.agentTranslationService.testConnection(config) }
        "模型连接测试成功。"
    }

    fun saveCustomAgent(agent: TranslationAgent, apiKey: String) {
        app.agentConfigRepository.saveCustomAgent(agent, apiKey)
        refreshAgentUi()
        message.value = "自定义智能体已保存。"
    }

    fun deleteAgent(agentId: String) {
        app.agentConfigRepository.deleteCustomAgent(agentId)
        refreshAgentUi()
        message.value = "自定义智能体已删除。"
    }

    fun translateCurrent(agent: TranslationAgent) = agentTask("正在使用“${agent.name}”翻译当前歌曲...") {
        val runtime = uiState.value.runtime
        require(!runtime.track.isEmpty && runtime.lyrics.lines.isNotEmpty()) { "当前歌曲没有可翻译的同步歌词。" }
        val values = withContext(Dispatchers.IO) { app.agentTranslationService.translate(app.agentConfigRepository.providerFor(agent), agent, runtime.track, runtime.lyrics.lines) }
        agentUi.value = agentUi.value.copy(preview = AgentTranslationPreview(runtime.track, runtime.lyrics.lines, values, agent.agentId, agent.name))
        "翻译完成，请预览并确认保存。"
    }

    fun translateTrack(track: LibraryTrack, agent: TranslationAgent) = agentTask("正在使用“${agent.name}”翻译：${track.title}") {
        val info = track.asTrackInfo()
        val lines = app.lyricsRepository.cached(info).lines
        require(lines.isNotEmpty()) { "请先下载这首歌的同步歌词。" }
        val values = withContext(Dispatchers.IO) { app.agentTranslationService.translate(app.agentConfigRepository.providerFor(agent), agent, info, lines) }
        agentUi.value = agentUi.value.copy(preview = AgentTranslationPreview(info, lines, values, agent.agentId, agent.name))
        "翻译完成，请预览并确认保存。"
    }

    fun saveAgentPreview(values: Map<Long, String>) = task("正在保存智能体翻译...") {
        val preview = agentUi.value.preview ?: error("没有待保存的智能体翻译。")
        app.translationRepository.save(preview.track, preview.lines, values, "agent", preview.agentId, preview.agentName)
        app.settingsRepository.setTranslationSource("agent")
        agentUi.value = agentUi.value.copy(preview = null)
        refreshTranslationStatuses()
        "已保存“${preview.agentName}”生成的智能体翻译。"
    }

    fun discardAgentPreview() {
        agentUi.value = agentUi.value.copy(preview = null)
    }

    fun saveClientId(clientId: String) = viewModelScope.launch {
        if (clientId.trim() != uiState.value.settings.spotifyClientId) app.spotifyAuthRepository.logout()
        app.settingsRepository.setSpotifyClientId(clientId)
        message.value = "Spotify Client ID 已保存。"
    }

    fun loginSpotify() = task("正在等待浏览器完成 Spotify 登录...") {
        app.spotifyAuthRepository.login(uiState.value.settings.spotifyClientId)
        groups.value = app.libraryRepository.refresh(uiState.value.settings.spotifyClientId)
        refreshDownloadedTracks()
        refreshTranslationStatuses()
        "Spotify 登录成功，音乐库已刷新。"
    }

    fun logoutSpotify() {
        app.spotifyAuthRepository.logout()
        message.value = "已退出 Spotify 登录，本地音乐库缓存仍保留。"
    }

    fun refreshLibrary() = task("正在刷新 Spotify 音乐库...") {
        groups.value = app.libraryRepository.refresh(uiState.value.settings.spotifyClientId)
        refreshDownloadedTracks()
        refreshTranslationStatuses()
        "音乐库刷新完成：${groups.value.size} 个分组。"
    }

    fun selectGroup(group: LibraryGroup?) {
        selectedGroup.value = group
    }

    fun downloadTrack(track: LibraryTrack) {
        if (trackKey(track.asTrackInfo()) in downloadedTracks.value) {
            message.value = "${track.title}：歌词已下载。"
            return
        }
        task("正在下载：${track.title}") {
            val result = app.lyricsRepository.download(track.asTrackInfo())
            refreshDownloadedTracks()
            "${track.title}：${result.status.name}"
        }
    }

    fun downloadGroup(group: LibraryGroup) {
        if (group.tracks.isNotEmpty() && group.tracks.all { trackKey(it.asTrackInfo()) in downloadedTracks.value }) {
            message.value = "${group.name}：歌词已全部下载。"
            return
        }
        val request = OneTimeWorkRequestBuilder<BatchLyricsWorker>()
            .setInputData(workDataOf(BatchLyricsWorker.KEY_GROUP_ID to group.spotifyId))
            .addTag("lyrics-download")
            .build()
        WorkManager.getInstance(getApplication()).enqueueUniqueWork("lyrics-${group.spotifyId}", ExistingWorkPolicy.REPLACE, request)
        message.value = "已提交 ${group.name} 的 ${group.tracks.size} 首歌词下载任务。"
        downloadProgress.value = DownloadProgress(0, group.tracks.size, "", true)
        downloadObserver?.cancel()
        downloadObserver = viewModelScope.launch {
            WorkManager.getInstance(getApplication()).getWorkInfoByIdFlow(request.id).filterNotNull().collect { info ->
                val current = info.progress.getInt(BatchLyricsWorker.KEY_CURRENT, 0)
                val total = info.progress.getInt(BatchLyricsWorker.KEY_TOTAL, group.tracks.size)
                val track = info.progress.getString(BatchLyricsWorker.KEY_TRACK).orEmpty()
                val running = !info.state.isFinished
                refreshDownloadedTracks()
                downloadProgress.value = DownloadProgress(
                    if (info.state == WorkInfo.State.SUCCEEDED) group.tracks.size else current,
                    total,
                    track,
                    running,
                )
                if (info.state == WorkInfo.State.SUCCEEDED) message.value = "${group.name} 的歌词下载完成。"
                if (info.state == WorkInfo.State.FAILED) message.value = "${group.name} 的歌词下载失败。"
            }
        }
    }

    fun cancelDownloads() {
        WorkManager.getInstance(getApplication()).cancelAllWorkByTag("lyrics-download")
        downloadProgress.value = null
        message.value = "已取消批量歌词下载。"
    }

    fun translateGroup(group: LibraryGroup, agent: TranslationAgent) {
        val request = OneTimeWorkRequestBuilder<BatchAgentTranslationWorker>()
            .setInputData(workDataOf(BatchAgentTranslationWorker.KEY_GROUP_ID to group.spotifyId, BatchAgentTranslationWorker.KEY_AGENT_ID to agent.agentId))
            .addTag("agent-translation")
            .build()
        WorkManager.getInstance(getApplication()).enqueueUniqueWork("agent-${group.spotifyId}", ExistingWorkPolicy.REPLACE, request)
        agentUi.value = agentUi.value.copy(progress = AgentProgress(0, group.tracks.size, 0, 0, 0, "", true))
        agentObserver?.cancel()
        agentObserver = viewModelScope.launch {
            WorkManager.getInstance(getApplication()).getWorkInfoByIdFlow(request.id).filterNotNull().collect { info ->
                val data = if (info.state.isFinished) info.outputData else info.progress
                val progress = AgentProgress(
                    data.getInt(BatchAgentTranslationWorker.KEY_CURRENT, 0),
                    data.getInt(BatchAgentTranslationWorker.KEY_TOTAL, group.tracks.size),
                    data.getInt(BatchAgentTranslationWorker.KEY_SUCCESS, 0),
                    data.getInt(BatchAgentTranslationWorker.KEY_SKIPPED, 0),
                    data.getInt(BatchAgentTranslationWorker.KEY_FAILED, 0),
                    data.getString(BatchAgentTranslationWorker.KEY_TRACK).orEmpty(),
                    !info.state.isFinished,
                )
                agentUi.value = agentUi.value.copy(progress = progress)
                refreshTranslationStatuses()
                if (info.state.isFinished) message.value = "批量翻译完成：成功 ${progress.success}，跳过 ${progress.skipped}，失败 ${progress.failed}。"
            }
        }
    }

    fun cancelAgentTranslation() {
        WorkManager.getInstance(getApplication()).cancelAllWorkByTag("agent-translation")
        agentUi.value = agentUi.value.copy(progress = null)
        message.value = "已取消批量智能体翻译。"
    }

    fun importLrc(content: String) = task("正在导入 LRC...") {
        val track = uiState.value.runtime.track
        require(!track.isEmpty) { "Spotify 当前没有播放歌曲。" }
        app.lyricsRepository.importLrc(track, content)
        "已为 ${track.displayName} 导入同步歌词；重新播放或重启悬浮歌词后生效。"
    }

    fun saveTranslations(values: Map<Long, String>, source: String = "user") = task("正在保存逐句翻译...") {
        val state = uiState.value.runtime
        require(!state.track.isEmpty && state.lyrics.lines.isNotEmpty()) { "当前歌曲没有可编辑的同步歌词。" }
        val metadata = app.translationRepository.agentMetadata(state.track)
        app.translationRepository.save(state.track, state.lyrics.lines, values, source, metadata.first, metadata.second)
        refreshTranslationStatuses()
        "已保存 ${values.count { it.value.isNotBlank() }} 句${if (source == "agent") "智能体" else "用户"}翻译。"
    }

    fun translationsForCurrent(source: String): Map<Long, String> {
        val track = uiState.value.runtime.track
        return if (track.isEmpty) emptyMap() else app.translationRepository.loadSync(track, source)
    }

    fun clearMessage() {
        message.value = ""
    }

    private fun refreshDownloadedTracks() {
        downloadedTracks.value = cachedTrackKeys(groups.value)
    }

    private fun agentUiState() = AgentUiState(
        app.agentConfigRepository.agents(),
        app.agentConfigRepository.globalProvider().copy(apiKey = ""),
        statuses = translationStatuses(groups.value),
    )

    private fun refreshAgentUi() {
        agentUi.value = agentUi.value.copy(agents = app.agentConfigRepository.agents(), provider = app.agentConfigRepository.globalProvider().copy(apiKey = ""))
    }

    private fun refreshTranslationStatuses() {
        agentUi.value = agentUi.value.copy(statuses = translationStatuses(groups.value))
    }

    private fun translationStatuses(libraryGroups: List<LibraryGroup>) = libraryGroups.asSequence()
        .flatMap { it.tracks.asSequence() }
        .associate { track ->
            val info = track.asTrackInfo()
            trackKey(info) to app.translationRepository.status(info, app.lyricsRepository.cached(info).lines)
        }

    private fun cachedTrackKeys(libraryGroups: List<LibraryGroup>): Set<String> =
        libraryGroups.asSequence()
            .flatMap { it.tracks.asSequence() }
            .filter { app.lyricsRepository.isCached(it.asTrackInfo()) }
            .map { trackKey(it.asTrackInfo()) }
            .toSet()

    private fun task(startMessage: String, block: suspend () -> String) {
        if (busy.value) return
        viewModelScope.launch {
            busy.value = true
            message.value = startMessage
            message.value = runCatching { block() }.getOrElse { errorMessage(it) }
            busy.value = false
        }
    }

    private fun agentTask(startMessage: String, block: suspend () -> String) {
        if (agentUi.value.busy) return
        viewModelScope.launch {
            agentUi.value = agentUi.value.copy(status = startMessage, busy = true)
            val result = runCatching { block() }.getOrElse(::errorMessage)
            agentUi.value = agentUi.value.copy(status = result, busy = false)
            message.value = result
        }
    }

    private fun errorMessage(error: Throwable): String =
        error.message?.takeIf(String::isNotBlank) ?: "${error::class.simpleName ?: "未知错误"}，请检查模型配置和网络连接。"
}
