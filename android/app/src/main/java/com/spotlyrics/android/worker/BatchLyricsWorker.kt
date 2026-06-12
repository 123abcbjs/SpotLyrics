package com.spotlyrics.android.worker

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.Data
import androidx.work.WorkerParameters
import com.spotlyrics.android.SpotLyricsApp
import com.spotlyrics.android.model.LyricsDownloadStatus
import kotlinx.coroutines.delay

class BatchLyricsWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as SpotLyricsApp
        val groupId = inputData.getString(KEY_GROUP_ID) ?: return Result.failure()
        val group = app.libraryRepository.loadCache().firstOrNull { it.spotifyId == groupId } ?: return Result.failure()
        group.tracks.forEachIndexed { index, track ->
            var result = app.lyricsRepository.download(track.asTrackInfo())
            if (result.status == LyricsDownloadStatus.RATE_LIMITED) {
                delay((result.message.toLongOrNull() ?: 2).coerceIn(1, 10) * 1000)
                result = app.lyricsRepository.download(track.asTrackInfo())
            }
            setProgress(Data.Builder().putInt(KEY_CURRENT, index + 1).putInt(KEY_TOTAL, group.tracks.size).putString(KEY_TRACK, track.title).build())
        }
        return Result.success(Data.Builder().putInt(KEY_CURRENT, group.tracks.size).putInt(KEY_TOTAL, group.tracks.size).build())
    }

    companion object {
        const val KEY_GROUP_ID = "group_id"
        const val KEY_CURRENT = "current"
        const val KEY_TOTAL = "total"
        const val KEY_TRACK = "track"
    }
}
