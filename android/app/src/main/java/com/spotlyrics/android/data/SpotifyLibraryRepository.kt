package com.spotlyrics.android.data

import android.content.Context
import com.spotlyrics.android.model.LibraryGroup
import com.spotlyrics.android.model.LibraryTrack
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

class SpotifyRateLimitException(val retryAfter: Int) : RuntimeException("Spotify 请求过于频繁")

class SpotifyLibraryRepository(
    context: Context,
    private val auth: SpotifyAuthRepository,
) {
    private val cacheFile = File(context.filesDir, "spotify_library.json")

    fun loadCache(): List<LibraryGroup> = runCatching {
        val groups = JSONObject(cacheFile.readText(Charsets.UTF_8)).optJSONArray("groups") ?: JSONArray()
        List(groups.length()) { groupFromJson(groups.getJSONObject(it)) }
    }.getOrDefault(emptyList())

    suspend fun refresh(clientId: String): List<LibraryGroup> = withContext(Dispatchers.IO) {
        val groups = mutableListOf<LibraryGroup>()
        groups += LibraryGroup(
            "liked",
            "喜欢的歌曲",
            "liked",
            paginate("$API_ROOT/me/tracks", clientId).mapNotNull { trackFromJson(it.optJSONObject("track")) },
        )
        paginate("$API_ROOT/me/albums", clientId).forEach { item ->
            val album = item.optJSONObject("album") ?: return@forEach
            val tracks = pageItems(album.optJSONObject("tracks") ?: JSONObject(), clientId)
                .mapNotNull { trackFromJson(it, album) }
            groups += LibraryGroup(album.optString("id"), album.optString("name", "未命名专辑"), "album", tracks)
        }
        paginate("$API_ROOT/me/playlists", clientId).forEach { playlist ->
            val id = playlist.optString("id")
            val itemsUrl = playlist.optJSONObject("items")?.optString("href")
                ?.takeIf(String::isNotBlank)
                ?: playlist.optJSONObject("tracks")?.optString("href")?.takeIf(String::isNotBlank)
                ?: "$API_ROOT/playlists/$id/items"
            val tracks = runCatching {
                paginate(itemsUrl, clientId).mapNotNull { trackFromJson(it.optJSONObject("item") ?: it.optJSONObject("track")) }
            }.getOrDefault(emptyList())
            groups += LibraryGroup(id, playlist.optString("name", "未命名歌单"), "playlist", tracks)
        }
        save(groups)
        groups
    }

    private suspend fun paginate(url: String, clientId: String): List<JSONObject> {
        val separator = if ('?' in url) '&' else '?'
        return pageItems(JSONObject().put("items", JSONArray()).put("next", "$url${separator}limit=50"), clientId)
    }

    private suspend fun pageItems(first: JSONObject, clientId: String): List<JSONObject> {
        val result = mutableListOf<JSONObject>()
        var page = first
        while (true) {
            page.optJSONArray("items")?.let { items ->
                repeat(items.length()) { index -> items.optJSONObject(index)?.let(result::add) }
            }
            val next = page.optString("next").takeIf { it.isNotBlank() && it != "null" } ?: break
            page = request(next, clientId)
        }
        return result
    }

    private suspend fun request(url: String, clientId: String): JSONObject {
        val connection = URL(url).openConnection() as HttpURLConnection
        connection.connectTimeout = 20_000
        connection.readTimeout = 20_000
        connection.setRequestProperty("Authorization", "Bearer ${auth.accessToken(clientId)}")
        return try {
            if (connection.responseCode == 429) throw SpotifyRateLimitException(connection.getHeaderField("Retry-After")?.toIntOrNull() ?: 1)
            if (connection.responseCode !in 200..299) throw SpotifyAuthException("Spotify 请求失败：HTTP ${connection.responseCode}")
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }

    private fun trackFromJson(data: JSONObject?, albumOverride: JSONObject? = null): LibraryTrack? {
        if (data == null || data.optString("name").isBlank()) return null
        val album = albumOverride ?: data.optJSONObject("album") ?: JSONObject()
        val artistsArray = data.optJSONArray("artists") ?: JSONArray()
        val artists = List(artistsArray.length()) { artistsArray.optJSONObject(it)?.optString("name").orEmpty() }
            .filter(String::isNotBlank).joinToString(", ")
        return LibraryTrack(data.optString("id"), data.optString("name"), artists, album.optString("name"), data.optLong("duration_ms"))
    }

    private fun save(groups: List<LibraryGroup>) {
        val payload = JSONObject().put("groups", JSONArray(groups.map(::groupToJson)))
        val temp = File(cacheFile.parentFile, "${cacheFile.name}.tmp")
        temp.writeText(payload.toString(), Charsets.UTF_8)
        check(temp.renameTo(cacheFile) || run { temp.copyTo(cacheFile, overwrite = true); temp.delete(); true })
    }

    private fun groupToJson(group: LibraryGroup) = JSONObject()
        .put("spotify_id", group.spotifyId).put("name", group.name).put("kind", group.kind)
        .put("tracks", JSONArray(group.tracks.map { track ->
            JSONObject().put("spotify_id", track.spotifyId).put("title", track.title).put("artist", track.artist)
                .put("album", track.album).put("duration_ms", track.durationMs)
        }))

    private fun groupFromJson(data: JSONObject): LibraryGroup {
        val tracks = data.optJSONArray("tracks") ?: JSONArray()
        return LibraryGroup(
            data.optString("spotify_id"), data.optString("name"), data.optString("kind"),
            List(tracks.length()) { index ->
                tracks.getJSONObject(index).let {
                    LibraryTrack(it.optString("spotify_id"), it.optString("title"), it.optString("artist"), it.optString("album"), it.optLong("duration_ms"))
                }
            },
        )
    }

    companion object {
        private const val API_ROOT = "https://api.spotify.com/v1"
    }
}
