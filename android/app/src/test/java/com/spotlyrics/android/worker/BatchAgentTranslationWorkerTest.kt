package com.spotlyrics.android.worker

import com.spotlyrics.android.model.LyricsLine
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BatchAgentTranslationWorkerTest {
    @Test
    fun skipsMissingExistingAndAllChineseLyrics() {
        assertTrue(BatchAgentTranslationWorker.shouldSkip(emptyList(), false))
        assertTrue(BatchAgentTranslationWorker.shouldSkip(listOf(LyricsLine(1, "hello")), true))
        assertTrue(BatchAgentTranslationWorker.shouldSkip(listOf(LyricsLine(1, "你好")), false))
        assertFalse(BatchAgentTranslationWorker.shouldSkip(listOf(LyricsLine(1, "hello")), false))
    }
}
