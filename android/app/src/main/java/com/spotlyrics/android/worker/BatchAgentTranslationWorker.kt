package com.spotlyrics.android.worker

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.CoroutineWorker
import androidx.work.Data
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import com.spotlyrics.android.R
import com.spotlyrics.android.SpotLyricsApp
import com.spotlyrics.android.data.TranslationRepository

class BatchAgentTranslationWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as SpotLyricsApp
        val groupId = inputData.getString(KEY_GROUP_ID) ?: return Result.failure()
        val agentId = inputData.getString(KEY_AGENT_ID) ?: return Result.failure()
        val group = app.libraryRepository.loadCache().firstOrNull { it.spotifyId == groupId } ?: return Result.failure()
        val agent = app.agentConfigRepository.agents().firstOrNull { it.agentId == agentId } ?: return Result.failure()
        val provider = app.agentConfigRepository.providerFor(agent)
        if (!provider.isComplete) return Result.failure()
        var success = 0
        var skipped = 0
        var failed = 0
        setForeground(progressInfo(0, group.tracks.size, "准备批量翻译"))
        group.tracks.forEachIndexed { index, track ->
            if (isStopped) return Result.failure(progress(index, group.tracks.size, success, skipped, failed, track.title))
            val info = track.asTrackInfo()
            val lines = app.lyricsRepository.cached(info).lines
            if (shouldSkip(lines, app.translationRepository.loadSync(info, "agent").isNotEmpty())) {
                skipped++
            } else {
                runCatching {
                    val values = app.agentTranslationService.translate(provider, agent, info, lines)
                    app.translationRepository.save(info, lines, values, "agent", agent.agentId, agent.name)
                }.onSuccess { success++ }.onFailure { failed++ }
            }
            val data = progress(index + 1, group.tracks.size, success, skipped, failed, track.title)
            setProgress(data)
            setForeground(progressInfo(index + 1, group.tracks.size, track.title))
        }
        return Result.success(progress(group.tracks.size, group.tracks.size, success, skipped, failed, ""))
    }

    private fun progress(current: Int, total: Int, success: Int, skipped: Int, failed: Int, track: String) =
        Data.Builder().putInt(KEY_CURRENT, current).putInt(KEY_TOTAL, total).putInt(KEY_SUCCESS, success)
            .putInt(KEY_SKIPPED, skipped).putInt(KEY_FAILED, failed).putString(KEY_TRACK, track).build()

    private fun progressInfo(current: Int, total: Int, track: String): ForegroundInfo {
        val manager = applicationContext.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL_ID, "SpotLyrics 批量翻译", NotificationManager.IMPORTANCE_LOW))
        val notification = NotificationCompat.Builder(applicationContext, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("SpotLyrics 正在批量翻译")
            .setContentText(if (track.isBlank()) "$current/$total" else "$current/$total · $track")
            .setProgress(total.coerceAtLeast(1), current, false)
            .setOngoing(true)
            .build()
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ForegroundInfo(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            ForegroundInfo(NOTIFICATION_ID, notification)
        }
    }

    companion object {
        const val KEY_GROUP_ID = "group_id"
        const val KEY_AGENT_ID = "agent_id"
        const val KEY_CURRENT = "current"
        const val KEY_TOTAL = "total"
        const val KEY_SUCCESS = "success"
        const val KEY_SKIPPED = "skipped"
        const val KEY_FAILED = "failed"
        const val KEY_TRACK = "track"
        private const val CHANNEL_ID = "spotlyrics_agent_translation"
        private const val NOTIFICATION_ID = 1002

        internal fun shouldSkip(lines: List<com.spotlyrics.android.model.LyricsLine>, hasAgentTranslation: Boolean) =
            lines.isEmpty() || hasAgentTranslation || lines.none { !TranslationRepository.containsChinese(it.text) }
    }
}
