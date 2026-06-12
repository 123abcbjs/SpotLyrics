package com.spotlyrics.android.data

import android.content.Context
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.settingsDataStore by preferencesDataStore("spotlyrics_settings")

data class AppSettings(
    val overlayVisible: Boolean = true,
    val overlayLocked: Boolean = false,
    val overlayX: Int = 40,
    val overlayY: Int = 180,
    val overlayWidthPercent: Int = 80,
    val colorTheme: String = "yellow",
    val fontSize: String = "large",
    val fontFamily: String = "sans",
    val fontBold: Boolean = true,
    val fontWeight: Int = 700,
    val fontItalic: Boolean = false,
    val outlineColor: String = "black",
    val outlineWidth: Int = 4,
    val overlayLineCount: Int = 2,
    val showTranslations: Boolean = true,
    val translationSource: String = "user",
    val lyricsOffsetMs: Int = 0,
    val spotifyClientId: String = "",
)

class SettingsRepository(private val context: Context) {
    private object Keys {
        val overlayVisible = booleanPreferencesKey("overlay_visible")
        val overlayLocked = booleanPreferencesKey("overlay_locked")
        val overlayX = intPreferencesKey("overlay_x")
        val overlayY = intPreferencesKey("overlay_y")
        val overlayWidthPercent = intPreferencesKey("overlay_width_percent")
        val colorTheme = stringPreferencesKey("color_theme")
        val fontSize = stringPreferencesKey("font_size")
        val fontFamily = stringPreferencesKey("font_family")
        val fontBold = booleanPreferencesKey("font_bold")
        val fontWeight = intPreferencesKey("font_weight")
        val fontItalic = booleanPreferencesKey("font_italic")
        val outlineColor = stringPreferencesKey("outline_color")
        val outlineWidth = intPreferencesKey("outline_width")
        val overlayLineCount = intPreferencesKey("overlay_line_count")
        val showTranslations = booleanPreferencesKey("show_translations")
        val translationSource = stringPreferencesKey("translation_source")
        val lyricsOffsetMs = intPreferencesKey("lyrics_offset_ms")
        val spotifyClientId = stringPreferencesKey("spotify_client_id")
    }

    val settings: Flow<AppSettings> = context.settingsDataStore.data.map { values ->
        AppSettings(
            overlayVisible = values[Keys.overlayVisible] ?: true,
            overlayLocked = values[Keys.overlayLocked] ?: false,
            overlayX = values[Keys.overlayX] ?: 40,
            overlayY = values[Keys.overlayY] ?: 180,
            overlayWidthPercent = values[Keys.overlayWidthPercent] ?: 80,
            colorTheme = values[Keys.colorTheme] ?: "yellow",
            fontSize = values[Keys.fontSize] ?: "large",
            fontFamily = values[Keys.fontFamily] ?: "sans",
            fontBold = values[Keys.fontBold] ?: true,
            fontWeight = values[Keys.fontWeight] ?: if (values[Keys.fontBold] ?: true) 700 else 400,
            fontItalic = values[Keys.fontItalic] ?: false,
            outlineColor = values[Keys.outlineColor] ?: "black",
            outlineWidth = values[Keys.outlineWidth] ?: 4,
            overlayLineCount = values[Keys.overlayLineCount] ?: 2,
            showTranslations = values[Keys.showTranslations] ?: true,
            translationSource = values[Keys.translationSource] ?: "user",
            lyricsOffsetMs = values[Keys.lyricsOffsetMs] ?: 0,
            spotifyClientId = values[Keys.spotifyClientId] ?: "",
        )
    }

    suspend fun setOverlayState(visible: Boolean? = null, locked: Boolean? = null, x: Int? = null, y: Int? = null) {
        context.settingsDataStore.edit {
            visible?.let { value -> it[Keys.overlayVisible] = value }
            locked?.let { value -> it[Keys.overlayLocked] = value }
            x?.let { value -> it[Keys.overlayX] = value }
            y?.let { value -> it[Keys.overlayY] = value }
        }
    }

    suspend fun setAppearance(theme: String? = null, size: String? = null, family: String? = null, bold: Boolean? = null, fontWeight: Int? = null, italic: Boolean? = null, outline: String? = null, outlineWidth: Int? = null, widthPercent: Int? = null, lineCount: Int? = null, showTranslations: Boolean? = null) {
        context.settingsDataStore.edit {
            theme?.let { value -> it[Keys.colorTheme] = value }
            size?.let { value -> it[Keys.fontSize] = value }
            family?.let { value -> it[Keys.fontFamily] = value }
            bold?.let { value -> it[Keys.fontBold] = value }
            fontWeight?.let { value -> it[Keys.fontWeight] = value.coerceIn(100, 900) }
            italic?.let { value -> it[Keys.fontItalic] = value }
            outline?.let { value -> it[Keys.outlineColor] = value }
            outlineWidth?.let { value -> it[Keys.outlineWidth] = value.coerceIn(0, 12) }
            widthPercent?.let { value -> it[Keys.overlayWidthPercent] = value.coerceIn(40, 100) }
            lineCount?.let { value -> it[Keys.overlayLineCount] = if (value == 1) 1 else 2 }
            showTranslations?.let { value -> it[Keys.showTranslations] = value }
        }
    }

    suspend fun setOffset(value: Int) = context.settingsDataStore.edit { it[Keys.lyricsOffsetMs] = value.coerceIn(-5000, 5000) }
    suspend fun setSpotifyClientId(value: String) = context.settingsDataStore.edit { it[Keys.spotifyClientId] = value.trim() }
    suspend fun setTranslationSource(value: String) = context.settingsDataStore.edit {
        it[Keys.translationSource] = if (value == "agent") "agent" else "user"
    }
}
