package com.spotlyrics.android.data

import android.content.Context
import android.util.Base64
import com.spotlyrics.android.model.LyricsLine
import com.spotlyrics.android.model.ModelProviderConfig
import com.spotlyrics.android.model.TrackInfo
import com.spotlyrics.android.model.TranslationAgent
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

class AgentTranslationException(message: String) : RuntimeException(message)

class AgentConfigRepository(private val context: Context) {
    private val preferences = context.getSharedPreferences("agent_translation", Context.MODE_PRIVATE)
    private val cipher = TokenCipher("spotlyrics_agent_credentials")

    fun globalProvider(): ModelProviderConfig {
        val keys = credentials()
        return ModelProviderConfig(
            preferences.getString("base_url", "").orEmpty(),
            preferences.getString("model", "").orEmpty(),
            keys.optString("global"),
        )
    }

    fun saveGlobalProvider(config: ModelProviderConfig) {
        preferences.edit().putString("base_url", config.baseUrl.trim()).putString("model", config.model.trim()).apply()
        val keys = credentials()
        if (config.apiKey.isNotBlank()) keys.put("global", config.apiKey.trim())
        saveCredentials(keys)
    }

    fun agents(): List<TranslationAgent> = builtinAgents() + runCatching {
        val values = JSONArray(preferences.getString("custom_agents", "[]"))
        buildList {
            for (index in 0 until values.length()) add(values.getJSONObject(index).toAgent())
        }
    }.getOrDefault(emptyList())

    fun saveCustomAgent(agent: TranslationAgent, apiKey: String): TranslationAgent {
        require(!agent.builtin) { "系统智能体不可修改。" }
        val saved = agent.copy(
            agentId = agent.agentId.ifBlank { "custom-${UUID.randomUUID()}" },
            name = agent.name.trim(),
            description = agent.description.trim(),
            systemPrompt = agent.systemPrompt.trim(),
            baseUrl = agent.baseUrl.trim(),
            model = agent.model.trim(),
        )
        val custom = agents().filterNot { it.builtin || it.agentId == saved.agentId } + saved
        preferences.edit().putString("custom_agents", JSONArray(custom.map(TranslationAgent::toJson)).toString()).apply()
        val keys = credentials()
        if (apiKey.isNotBlank()) keys.put(saved.agentId, apiKey.trim()) else if (saved.useGlobalProvider) keys.remove(saved.agentId)
        saveCredentials(keys)
        return saved
    }

    fun deleteCustomAgent(agentId: String) {
        val custom = agents().filterNot { it.builtin || it.agentId == agentId }
        preferences.edit().putString("custom_agents", JSONArray(custom.map(TranslationAgent::toJson)).toString()).apply()
        saveCredentials(credentials().apply { remove(agentId) })
    }

    fun providerFor(agent: TranslationAgent): ModelProviderConfig =
        if (agent.useGlobalProvider) globalProvider()
        else ModelProviderConfig(agent.baseUrl, agent.model, credentials().optString(agent.agentId))

    fun apiKeyFor(agentId: String) = credentials().optString(agentId)

    private fun builtinAgents(): List<TranslationAgent> = runCatching {
        val values = JSONArray(context.assets.open("builtin_translation_agents.json").bufferedReader().use { it.readText() })
        buildList {
            for (index in 0 until values.length()) {
                val value = values.getJSONObject(index)
                add(TranslationAgent(value.getString("agent_id"), value.getString("name"), value.getString("description"), value.getString("system_prompt"), true))
            }
        }
    }.getOrDefault(BUILTIN_AGENTS)

    private fun credentials(): JSONObject = runCatching {
        val value = preferences.getString("credentials", null) ?: return@runCatching JSONObject()
        JSONObject(cipher.decrypt(Base64.decode(value, Base64.NO_WRAP)).toString(Charsets.UTF_8))
    }.getOrDefault(JSONObject())

    private fun saveCredentials(value: JSONObject) {
        val encrypted = cipher.encrypt(value.toString().toByteArray())
        preferences.edit().putString("credentials", Base64.encodeToString(encrypted, Base64.NO_WRAP)).apply()
    }
}

class AgentTranslationService {
    fun testConnection(config: ModelProviderConfig) {
        request(config, JSONArray().put(message("user", "只回复 OK")), false, 16)
    }

    fun translate(config: ModelProviderConfig, agent: TranslationAgent, track: TrackInfo, lines: List<LyricsLine>): Map<Long, String> {
        val targets = lines.filterNot { TranslationRepository.containsChinese(it.text) }
        if (targets.isEmpty()) throw AgentTranslationException("当前歌曲没有需要翻译的非中文歌词。")
        val numbered = JSONArray(targets.map { JSONObject().put("id", it.timeMs).put("text", it.text) })
        val prompt = "歌曲：${track.title}\n歌手：${track.artist}\n将下面歌词翻译为简体中文。只返回 JSON 对象，格式为 " +
            "{\"translations\":[{\"id\":123,\"text\":\"译文\"}]}。必须保留每个 id，不能遗漏、增加或修改 id。\n歌词：$numbered"
        val messages = JSONArray()
            .put(message("system", agent.systemPrompt + "\n输出必须是严格 JSON。"))
            .put(message("user", prompt))
        val expected = targets.mapTo(hashSetOf(), LyricsLine::timeMs)
        return try {
            parse(request(config, messages, true), expected)
        } catch (first: AgentTranslationException) {
            try { parse(request(config, messages, false), expected) } catch (_: AgentTranslationException) { throw first }
        }
    }

    internal fun parse(content: String, expected: Set<Long>): Map<Long, String> {
        val cleaned = content.trim().removePrefix("```json").removePrefix("```").removeSuffix("```").trim()
        val result = runCatching {
            val items = JSONObject(cleaned).getJSONArray("translations")
            buildMap {
                for (index in 0 until items.length()) {
                    val item = items.getJSONObject(index)
                    item.optString("text").trim().takeIf(String::isNotEmpty)?.let { put(item.getLong("id"), it) }
                }
            }
        }.getOrElse { throw AgentTranslationException("模型没有返回有效的逐句 JSON 翻译。") }
        if (result.keys != expected) throw AgentTranslationException("模型返回的歌词行不完整，未保存本次结果。")
        return result
    }

    private fun request(config: ModelProviderConfig, messages: JSONArray, jsonMode: Boolean, maxTokens: Int = 4096): String {
        if (!config.isComplete) throw AgentTranslationException("请先配置完整的 Base URL、API Key 和模型名称。")
        val endpoint = config.baseUrl.trimEnd('/').let { if (it.endsWith("/chat/completions")) it else "$it/chat/completions" }
        val payload = JSONObject().put("model", config.model).put("messages", messages).put("max_tokens", maxTokens)
        if (jsonMode) payload.put("response_format", JSONObject().put("type", "json_object"))
        val connection = URL(endpoint).openConnection() as HttpURLConnection
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.connectTimeout = 20_000
        connection.readTimeout = 90_000
        connection.setRequestProperty("Authorization", "Bearer ${config.apiKey}")
        connection.setRequestProperty("Content-Type", "application/json")
        connection.outputStream.use { it.write(payload.toString().toByteArray()) }
        return try {
            if (connection.responseCode !in 200..299) {
                val known = mapOf(401 to "API Key 无效或无权限。", 402 to "模型账户余额不足。", 429 to "模型请求过于频繁，请稍后重试。")
                val detail = runCatching { connection.errorStream?.bufferedReader()?.use { it.readText() }.orEmpty() }.getOrDefault("")
                throw AgentTranslationException(known[connection.responseCode] ?: "模型接口错误 HTTP ${connection.responseCode}：${detail.take(180)}")
            }
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
                .getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content")
        } catch (error: AgentTranslationException) {
            throw error
        } catch (error: Exception) {
            throw AgentTranslationException("无法连接模型接口：${error.message}")
        } finally {
            connection.disconnect()
        }
    }

    private fun message(role: String, content: String) = JSONObject().put("role", role).put("content", content)
}

private fun JSONObject.toAgent() = TranslationAgent(
    optString("agent_id"), optString("name"), optString("description"), optString("system_prompt"),
    false, optBoolean("use_global_provider", true), optString("base_url"), optString("model"),
)

private fun TranslationAgent.toJson() = JSONObject()
    .put("agent_id", agentId).put("name", name).put("description", description).put("system_prompt", systemPrompt)
    .put("use_global_provider", useGlobalProvider).put("base_url", baseUrl).put("model", model)

val BUILTIN_AGENTS = listOf(
    TranslationAgent("builtin-poetic", "诗意译者", "强调意象、节奏和中文诗性。", "你是一位精通中英双语的诗意译者。意韵优先，保留情感、意境和节奏；可自然使用古典或现代诗意表达，但不得遗漏、增加、合并歌词行，不输出歌词之外的文字。", true),
    TranslationAgent("builtin-ornate", "华丽演绎", "语言复杂、适度扩写，但不改变核心含义。", "你是一位文字炼金术士。使用华丽、细腻、富有修辞的中文重塑歌词，但不得改变核心含义，不得合并、遗漏或增加歌词行，不输出解释。", true),
    TranslationAgent("builtin-plain", "口语译者", "自然通俗、口语化、容易理解。", "你是朋友式的口语译者。把歌词译成自然、日常、容易理解的简体中文，不堆砌辞藻，不合并、遗漏或增加歌词行，不输出解释。", true),
    TranslationAgent("builtin-literal", "白描译者", "克制准确，不额外发挥。", "你是冷静克制的歌词译者。忠实、简洁、自然地翻译，不添加原文没有的信息，不删除核心信息，不合并、遗漏或增加歌词行，不输出解释。", true),
)
