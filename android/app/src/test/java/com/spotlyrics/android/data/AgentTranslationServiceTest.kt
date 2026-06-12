package com.spotlyrics.android.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class AgentTranslationServiceTest {
    private val service = AgentTranslationService()

    @Test
    fun parsesCompleteTimestampMappedJson() {
        assertEquals(
            mapOf(1000L to "你好", 2000L to "世界"),
            service.parse("""{"translations":[{"id":1000,"text":"你好"},{"id":2000,"text":"世界"}]}""", setOf(1000L, 2000L)),
        )
    }

    @Test
    fun rejectsIncompleteModelResult() {
        assertThrows(AgentTranslationException::class.java) {
            service.parse("""{"translations":[{"id":1000,"text":"你好"}]}""", setOf(1000L, 2000L))
        }
    }

    @Test
    fun detectsChineseLines() {
        assertTrue(TranslationRepository.containsChinese("Hello 世界"))
        assertFalse(TranslationRepository.containsChinese("Hello world"))
    }

    @Test
    fun incompleteConfigHasClearValidationState() {
        assertFalse(com.spotlyrics.android.model.ModelProviderConfig("https://example.com", "model", "").isComplete)
        assertTrue(com.spotlyrics.android.model.ModelProviderConfig("https://example.com", "model", "key").isComplete)
    }
}
