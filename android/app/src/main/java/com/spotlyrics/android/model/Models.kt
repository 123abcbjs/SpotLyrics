package com.spotlyrics.android.model

enum class PlaybackState { PLAYING, PAUSED, STOPPED }

data class TrackInfo(
    val title: String = "",
    val artist: String = "",
    val album: String = "",
    val durationMs: Long = 0,
) {
    val isEmpty: Boolean get() = title.isBlank()
    val displayName: String get() = if (artist.isBlank()) title else "$title - $artist"
}

data class PlaybackSnapshot(
    val track: TrackInfo = TrackInfo(),
    val positionMs: Long = 0,
    val state: PlaybackState = PlaybackState.STOPPED,
    val capturedElapsedMs: Long = 0,
    val spotifyAvailable: Boolean = false,
)

data class LyricsLine(val timeMs: Long, val text: String) : Comparable<LyricsLine> {
    override fun compareTo(other: LyricsLine): Int = compareValuesBy(this, other, LyricsLine::timeMs, LyricsLine::text)
}

data class LyricsResult(
    val lines: List<LyricsLine> = emptyList(),
    val source: String = "",
    val instrumental: Boolean = false,
)

enum class LyricsDownloadStatus { CACHED, DOWNLOADED, NOT_FOUND, NETWORK_ERROR, RATE_LIMITED }

data class LyricsDownloadResult(
    val status: LyricsDownloadStatus,
    val track: TrackInfo,
    val message: String = "",
)

data class ModelProviderConfig(
    val baseUrl: String = "",
    val model: String = "",
    val apiKey: String = "",
) {
    val isComplete get() = baseUrl.isNotBlank() && model.isNotBlank() && apiKey.isNotBlank()
}

data class TranslationAgent(
    val agentId: String,
    val name: String,
    val description: String,
    val systemPrompt: String,
    val builtin: Boolean = false,
    val useGlobalProvider: Boolean = true,
    val baseUrl: String = "",
    val model: String = "",
)

data class AgentTranslationPreview(
    val track: TrackInfo,
    val lines: List<LyricsLine>,
    val translations: Map<Long, String>,
    val agentId: String,
    val agentName: String,
)

data class LibraryTrack(
    val spotifyId: String,
    val title: String,
    val artist: String,
    val album: String,
    val durationMs: Long,
) {
    fun asTrackInfo() = TrackInfo(title, artist, album, durationMs)
}

data class LibraryGroup(
    val spotifyId: String,
    val name: String,
    val kind: String,
    val tracks: List<LibraryTrack> = emptyList(),
)

data class RuntimeState(
    val running: Boolean = false,
    val overlayVisible: Boolean = false,
    val overlayLocked: Boolean = false,
    val status: String = "尚未启动悬浮歌词",
    val track: TrackInfo = TrackInfo(),
    val lyrics: LyricsResult = LyricsResult(),
    val translations: Map<Long, String> = emptyMap(),
    val currentLine: String = "",
    val currentTranslation: String = "",
    val nextLine: String = "",
    val nextTranslation: String = "",
)
