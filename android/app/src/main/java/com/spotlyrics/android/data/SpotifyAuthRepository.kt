package com.spotlyrics.android.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.ServerSocket
import java.net.URL
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.SecureRandom

class SpotifyAuthException(message: String) : RuntimeException(message)

class SpotifyAuthRepository(private val context: Context) {
    companion object {
        const val REDIRECT_URI = "http://127.0.0.1:43821/callback"
        const val SCOPES = "playlist-read-private user-library-read"
    }

    private val preferences = context.getSharedPreferences("spotify_auth", Context.MODE_PRIVATE)
    private val cipher = TokenCipher()

    fun isLoggedIn(clientId: String): Boolean = clientId.isNotBlank() && loadTokens().optString("refresh_token").isNotBlank()

    suspend fun login(clientId: String) = withContext(Dispatchers.IO) {
        if (clientId.isBlank()) throw SpotifyAuthException("请先填写并保存 Spotify Client ID。")
        val verifier = randomUrlSafe(64)
        val challenge = Base64.encodeToString(
            MessageDigest.getInstance("SHA-256").digest(verifier.toByteArray()),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING,
        )
        val state = randomUrlSafe(24)
        val parameters = linkedMapOf(
            "client_id" to clientId,
            "response_type" to "code",
            "redirect_uri" to REDIRECT_URI,
            "scope" to SCOPES,
            "code_challenge_method" to "S256",
            "code_challenge" to challenge,
            "state" to state,
        )
        val server = runCatching { ServerSocket(43821, 1) }
            .getOrElse { throw SpotifyAuthException("无法启动 Spotify 登录回调端口 43821。") }
        try {
            server.soTimeout = 180_000
            val url = "https://accounts.spotify.com/authorize?${form(parameters)}"
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            val callback = runCatching {
                val socket = server.accept()
                socket.use {
                    val first = it.getInputStream().bufferedReader().readLine().orEmpty()
                    val path = first.split(" ").getOrNull(1).orEmpty()
                    val query = path.substringAfter('?', "")
                    val values = parseQuery(query)
                    val body = "Spotify authorization completed. You can close this window."
                    it.getOutputStream().bufferedWriter().use { writer ->
                        writer.write("HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: ${body.toByteArray().size}\r\nConnection: close\r\n\r\n$body")
                    }
                    values
                }
            }.getOrElse { throw SpotifyAuthException("Spotify 登录超时或被取消。") }
            if (callback["state"] != state || callback["code"].isNullOrBlank()) {
                throw SpotifyAuthException(callback["error"] ?: "Spotify 登录超时、取消或校验失败。")
            }
            saveTokens(
                tokenRequest(
                    mapOf(
                        "client_id" to clientId,
                        "grant_type" to "authorization_code",
                        "code" to callback.getValue("code"),
                        "redirect_uri" to REDIRECT_URI,
                        "code_verifier" to verifier,
                    )
                )
            )
        } finally {
            server.close()
        }
    }

    suspend fun accessToken(clientId: String): String = withContext(Dispatchers.IO) {
        var tokens = loadTokens()
        if (tokens.optString("refresh_token").isBlank()) throw SpotifyAuthException("Spotify 尚未登录。")
        if (tokens.optLong("expires_at") <= System.currentTimeMillis() + 60_000) {
            val refreshed = tokenRequest(
                mapOf(
                    "client_id" to clientId,
                    "grant_type" to "refresh_token",
                    "refresh_token" to tokens.getString("refresh_token"),
                )
            )
            if (!refreshed.has("refresh_token")) refreshed.put("refresh_token", tokens.getString("refresh_token"))
            saveTokens(refreshed)
            tokens = refreshed
        }
        tokens.getString("access_token")
    }

    fun logout() {
        preferences.edit().remove("tokens").apply()
    }

    private fun tokenRequest(values: Map<String, String>): JSONObject {
        val connection = URL("https://accounts.spotify.com/api/token").openConnection() as HttpURLConnection
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.connectTimeout = 20_000
        connection.readTimeout = 20_000
        connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
        connection.outputStream.use { it.write(form(values).toByteArray()) }
        return try {
            if (connection.responseCode !in 200..299) throw SpotifyAuthException("Spotify 登录失败：HTTP ${connection.responseCode}")
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() }).apply {
                put("expires_at", System.currentTimeMillis() + optLong("expires_in", 3600) * 1000)
            }
        } finally {
            connection.disconnect()
        }
    }

    private fun saveTokens(tokens: JSONObject) {
        val encrypted = cipher.encrypt(tokens.toString().toByteArray())
        preferences.edit().putString("tokens", Base64.encodeToString(encrypted, Base64.NO_WRAP)).apply()
    }

    private fun loadTokens(): JSONObject = runCatching {
        val stored = preferences.getString("tokens", null) ?: return@runCatching JSONObject()
        JSONObject(cipher.decrypt(Base64.decode(stored, Base64.NO_WRAP)).toString(Charsets.UTF_8))
    }.getOrDefault(JSONObject())

    private fun form(values: Map<String, String>) = values.entries.joinToString("&") {
        "${URLEncoder.encode(it.key, "UTF-8")}=${URLEncoder.encode(it.value, "UTF-8")}"
    }

    private fun parseQuery(query: String): Map<String, String> = query.split('&').filter { it.contains('=') }.associate {
        URLDecoder.decode(it.substringBefore('='), "UTF-8") to URLDecoder.decode(it.substringAfter('='), "UTF-8")
    }

    private fun randomUrlSafe(byteCount: Int): String {
        val bytes = ByteArray(byteCount).also(SecureRandom()::nextBytes)
        return Base64.encodeToString(bytes, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    }
}
