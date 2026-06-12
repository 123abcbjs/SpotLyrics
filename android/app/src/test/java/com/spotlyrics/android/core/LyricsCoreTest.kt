package com.spotlyrics.android.core

import com.spotlyrics.android.model.LyricsLine
import com.spotlyrics.android.model.PlaybackSnapshot
import com.spotlyrics.android.model.PlaybackState
import com.spotlyrics.android.model.TrackInfo
import org.junit.Assert.assertEquals
import org.junit.Test

class LyricsCoreTest {
    @Test
    fun parseLrcSupportsMultipleTimestampsAndOffset() {
        val lines = parseLrc(
            """
            [ar:Artist]
            [offset:100]
            [00:01.20][00:02.300]Hello
            [01:03]World
            """.trimIndent()
        )
        assertEquals(
            listOf(LyricsLine(1300, "Hello"), LyricsLine(2400, "Hello"), LyricsLine(63100, "World")),
            lines,
        )
    }

    @Test
    fun trackKeyIsStableForWhitespaceCaseAndRoundedDuration() {
        assertEquals(
            trackKey(TrackInfo(" Song ", "ARTIST", durationMs = 180_400)),
            trackKey(TrackInfo("song", "artist", durationMs = 180_000)),
        )
    }

    @Test
    fun synchronizerInterpolatesOnlyWhilePlayingAndClamps() {
        val sync = PlaybackSynchronizer()
        val track = TrackInfo("Song", "Artist", durationMs = 10_000)
        val playing = PlaybackSnapshot(track, 1000, PlaybackState.PLAYING, 5000, true)
        val paused = PlaybackSnapshot(track, 1000, PlaybackState.PAUSED, 5000, true)
        assertEquals(2500, sync.positionMs(playing, 6500))
        assertEquals(1000, sync.positionMs(paused, 6500))
        assertEquals(0, sync.positionMs(paused, 6500, -2000))
        assertEquals(10_000, sync.positionMs(paused, 6500, 20_000))
    }

    @Test
    fun synchronizerSelectsCurrentAndNextLines() {
        val sync = PlaybackSynchronizer()
        val lines = listOf(LyricsLine(1000, "one"), LyricsLine(2000, "two"))
        assertEquals("" to "one", sync.currentAndNext(lines, 500))
        assertEquals("one" to "two", sync.currentAndNext(lines, 1500))
        assertEquals("two" to "", sync.currentAndNext(lines, 2500))
    }
}
