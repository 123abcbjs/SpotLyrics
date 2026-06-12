package com.spotlyrics.android.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val SpotLyricsColors = darkColorScheme(
    primary = Color(0xFF5BE38C),
    secondary = Color(0xFF62D8FF),
    background = Color(0xFF101319),
    surface = Color(0xFF171B22),
    surfaceVariant = Color(0xFF25303A),
)

@Composable
fun SpotLyricsTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = SpotLyricsColors, content = content)
}
