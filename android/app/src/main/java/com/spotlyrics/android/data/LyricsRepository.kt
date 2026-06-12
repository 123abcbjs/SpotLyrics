package com.spotlyrics.android.data

import android.content.Context
import com.spotlyrics.android.core.formatLrc
import com.spotlyrics.android.core.parseLrc
import com.spotlyrics.android.core.trackKey
import com.spotlyrics.android.model.LyricsDownloadResult
import com.spotlyrics.android.model.LyricsDownloadStatus
import com.spotlyrics.android.model.LyricsResult
import com.spotlyrics.android.model.TrackInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class LyricsRepository(context: Context) {
    private val cacheDir = File(context.filesDir, "lyrics").apply { mkdirs() }
    private val manualDir = File(context.filesDir, "manual").apply { mkdirs() }

    suspend fun get(track: TrackInfo): LyricsResult = withContext(Dispatchers.IO) {
        val key = trackKey(track)
        manualFile(key).takeIf(File::isFile)?.let { return@withContext readFile(it, "manual") }
        cacheFile(key).takeIf(File::isFile)?.let { return@withContext readFile(it, "cache") }
        fetch(track).also { result ->
            if (result.lines.isNotEmpty()) cacheFile(key).writeText(formatLrc(result.lines), Charsets.UTF_8)
        }
    }

    fun isCached(track: TrackInfo): Boolean {
        val key = trackKey(track)
        return manualFile(key).isFile || cacheFile(key).isFile
    }

    fun cached(track: TrackInfo): LyricsResult {
        val key = trackKey(track)
        manualFile(key).takeIf(File::isFile)?.let { return readFile(it, "manual") }
        cacheFile(key).takeIf(File::isFile)?.let { return readFile(it, "cache") }
        return LyricsResult()
    }

    suspend fun importLrc(track: TrackInfo, content: String): LyricsResult = withContext(Dispatchers.IO) {
        val lines = parseLrc(content)
        require(lines.isNotEmpty()) { "所选文件不包含有效的同步歌词时间轴。" }
        manualFile(trackKey(track)).writeText(formatLrc(lines), Charsets.UTF_8)
        LyricsResult(lines, "manual")
    }

    suspend fun download(track: TrackInfo): LyricsDownloadResult = withContext(Dispatchers.IO) {
        if (isCached(track)) return@withContext LyricsDownloadResult(LyricsDownloadStatus.CACHED, track)
        try {
            val result = fetch(track, true)
            if (result.lines.isEmpty()) return@withContext LyricsDownloadResult(LyricsDownloadStatus.NOT_FOUND, track)
            cacheFile(trackKey(track)).writeText(formatLrc(result.lines), Charsets.UTF_8)
            LyricsDownloadResult(LyricsDownloadStatus.DOWNLOADED, track)
        } catch (error: HttpStatusException) {
            when (error.code) {
                404 -> LyricsDownloadResult(LyricsDownloadStatus.NOT_FOUND, track)
                429 -> LyricsDownloadResult(LyricsDownloadStatus.RATE_LIMITED, track, error.retryAfter)
                else -> LyricsDownloadResult(LyricsDownloadStatus.NETWORK_ERROR, track, "HTTP ${error.code}")
            }
        } catch (error: Exception) {
            LyricsDownloadResult(LyricsDownloadStatus.NETWORK_ERROR, track, error.message.orEmpty())
        }
    }

    private fun readFile(file: File, source: String) = LyricsResult(parseLrc(file.readText(Charsets.UTF_8)), source)
    private fun cacheFile(key: String) = File(cacheDir, "$key.lrc")
    private fun manualFile(key: String) = File(manualDir, "$key.lrc")

    private fun fetch(track: TrackInfo, raiseErrors: Boolean = false): LyricsResult {
        val query = mapOf(
            "track_name" to track.title,
            "artist_name" to track.artist,
            "duration" to ((track.durationMs + 500) / 1000).toString(),
        ).entries.joinToString("&") { "${it.key}=${URLEncoder.encode(it.value, "UTF-8")}" }
        val connection = URL("https://lrclib.net/api/get?$query").openConnection() as HttpURLConnection
        connection.connectTimeout = 8_000
        connection.readTimeout = 8_000
        connection.setRequestProperty("User-Agent", "SpotLyrics/1.0.0 (Android lyrics client)")
        return try {
            if (connection.responseCode !in 200..299) {
                if (raiseErrors) throw HttpStatusException(connection.responseCode, connection.getHeaderField("Retry-After").orEmpty())
                return LyricsResult(source = "unavailable")
            }
            val payload = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
            LyricsResult(
                lines = parseLrc(payload.optString("syncedLyrics")),
                source = "lrclib",
                instrumental = payload.optBoolean("instrumental"),
            )
        } catch (error: Exception) {
            if (raiseErrors) throw error
            LyricsResult(source = "unavailable")
        } finally {
            connection.disconnect()
        }
    }
}

class HttpStatusException(val code: Int, val retryAfter: String = "") : RuntimeException("HTTP $code")
