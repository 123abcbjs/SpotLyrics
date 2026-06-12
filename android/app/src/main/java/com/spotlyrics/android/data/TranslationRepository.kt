package com.spotlyrics.android.data

import android.content.Context
import com.spotlyrics.android.core.trackKey
import com.spotlyrics.android.model.LyricsLine
import com.spotlyrics.android.model.TrackInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File

class TranslationRepository(context: Context) {
    private val userDirectory = File(context.filesDir, "translations").apply { mkdirs() }
    private val agentDirectory = File(context.filesDir, "agent_translations").apply { mkdirs() }

    suspend fun load(track: TrackInfo, source: String = "user"): Map<Long, String> = withContext(Dispatchers.IO) {
        loadSync(track, source)
    }

    fun loadSync(track: TrackInfo, source: String = "user"): Map<Long, String> = runCatching {
        val json = JSONObject(path(track, source).readText(Charsets.UTF_8))
        val values = if (source == "agent") json.optJSONObject("translations") ?: JSONObject() else json
        buildMap {
            values.keys().forEach { key ->
                values.optString(key).trim().takeIf(String::isNotEmpty)?.let { put(key.toLong(), it) }
            }
        }
    }.getOrDefault(emptyMap())

    suspend fun save(
        track: TrackInfo,
        lines: List<LyricsLine>,
        translations: Map<Long, String>,
        source: String = "user",
        agentId: String = "",
        agentName: String = "",
    ) = withContext(Dispatchers.IO) {
        val validTimes = lines.mapTo(hashSetOf(), LyricsLine::timeMs)
        val values = JSONObject()
        translations.forEach { (time, text) ->
            if (time in validTimes && text.isNotBlank()) values.put(time.toString(), text.trim())
        }
        val payload = if (source == "agent") JSONObject()
            .put("agent_id", agentId)
            .put("agent_name", agentName)
            .put("translations", values) else values
        writeAtomic(path(track, source), payload)
    }

    fun availableSources(track: TrackInfo) = loadSync(track, "user").isNotEmpty() to loadSync(track, "agent").isNotEmpty()

    fun agentMetadata(track: TrackInfo): Pair<String, String> = runCatching {
        val json = JSONObject(path(track, "agent").readText(Charsets.UTF_8))
        json.optString("agent_id") to json.optString("agent_name")
    }.getOrDefault("" to "")

    fun status(track: TrackInfo, lines: List<LyricsLine>): String {
        if (lines.isEmpty()) return "无翻译"
        val userCount = loadSync(track, "user").size
        val agentCount = loadSync(track, "agent").size
        val agentTargetCount = lines.count { !containsChinese(it.text) }
        return when {
            userCount >= lines.size || (agentTargetCount > 0 && agentCount >= agentTargetCount) -> "可用翻译"
            userCount > 0 || agentCount > 0 -> "部分翻译"
            else -> "无翻译"
        }
    }

    private fun path(track: TrackInfo, source: String) =
        File(if (source == "agent") agentDirectory else userDirectory, "${trackKey(track)}.json")

    private fun writeAtomic(target: File, payload: JSONObject) {
        val temp = File.createTempFile("translation-", ".tmp", target.parentFile)
        temp.writeText(payload.toString(2), Charsets.UTF_8)
        check(temp.renameTo(target) || run { temp.copyTo(target, overwrite = true); temp.delete(); true })
    }

    companion object {
        fun containsChinese(value: String) = value.any { it.code in 0x3400..0x9fff }
    }
}
