package com.spotlyrics.android.core

import com.spotlyrics.android.model.LyricsLine
import com.spotlyrics.android.model.PlaybackSnapshot
import com.spotlyrics.android.model.PlaybackState
import com.spotlyrics.android.model.TrackInfo
import java.security.MessageDigest

private val timestampRegex = Regex("""\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?]""")
private val tagRegex = Regex("""^\[(ar|ti|al|by|offset|re|ve):""", RegexOption.IGNORE_CASE)

fun trackKey(track: TrackInfo): String {
    val normalized = listOf(
        track.title.lowercase().trim().split(Regex("\\s+")).joinToString(" "),
        track.artist.lowercase().trim().split(Regex("\\s+")).joinToString(" "),
        ((track.durationMs + 500) / 1000).toString(),
    ).joinToString("|")
    return MessageDigest.getInstance("SHA-256")
        .digest(normalized.toByteArray())
        .joinToString("") { "%02x".format(it) }
        .take(24)
}

fun parseLrc(content: String): List<LyricsLine> {
    val offset = Regex("""\[offset:([+-]?\d+)]""", RegexOption.IGNORE_CASE)
        .find(content)?.groupValues?.get(1)?.toLongOrNull() ?: 0L
    return content.lineSequence().flatMap { raw ->
        if (tagRegex.containsMatchIn(raw)) return@flatMap emptySequence()
        val matches = timestampRegex.findAll(raw).toList()
        if (matches.isEmpty()) return@flatMap emptySequence()
        val text = raw.replace(timestampRegex, "").trim()
        if (text.isBlank()) return@flatMap emptySequence()
        matches.asSequence().map { match ->
            val minutes = match.groupValues[1].toLong()
            val seconds = match.groupValues[2].toLong()
            val fraction = match.groupValues[3].ifBlank { "0" }.padEnd(3, '0').take(3).toLong()
            LyricsLine(((minutes * 60 + seconds) * 1000 + fraction + offset).coerceAtLeast(0), text)
        }
    }.distinct().sorted().toList()
}

fun formatLrc(lines: List<LyricsLine>): String = lines.joinToString("\n") { line ->
    val minutes = line.timeMs / 60_000
    val seconds = (line.timeMs % 60_000) / 1000.0
    "[%02d:%06.3f]%s".format(minutes, seconds, line.text)
}

class PlaybackSynchronizer {
    fun positionMs(snapshot: PlaybackSnapshot, nowElapsedMs: Long, offsetMs: Long = 0): Long {
        var position = snapshot.positionMs
        if (snapshot.state == PlaybackState.PLAYING) {
            position += (nowElapsedMs - snapshot.capturedElapsedMs).coerceAtLeast(0)
        }
        position += offsetMs
        if (snapshot.track.durationMs > 0) position = position.coerceAtMost(snapshot.track.durationMs)
        return position.coerceAtLeast(0)
    }

    fun currentIndex(lines: List<LyricsLine>, positionMs: Long): Int {
        var low = 0
        var high = lines.size
        while (low < high) {
            val mid = (low + high) ushr 1
            if (lines[mid].timeMs <= positionMs) low = mid + 1 else high = mid
        }
        return low - 1
    }

    fun currentAndNext(lines: List<LyricsLine>, positionMs: Long): Pair<String, String> {
        if (lines.isEmpty()) return "" to ""
        val index = currentIndex(lines, positionMs)
        if (index < 0) return "" to lines.first().text
        return lines[index].text to (lines.getOrNull(index + 1)?.text ?: "")
    }
}
