package com.spotlyrics.android

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import org.junit.Rule
import org.junit.Test

class MainActivityTest {
    @get:Rule
    val composeRule = createAndroidComposeRule<MainActivity>()

    @Test
    fun controlCenterShowsPermissionAndNavigationEntryPoints() {
        composeRule.onNodeWithText("SpotLyrics").assertIsDisplayed()
        composeRule.onNodeWithText("悬浮窗").assertIsDisplayed()
        composeRule.onNodeWithText("音乐库").assertIsDisplayed()
    }

    @Test
    fun displayPageShowsSyncedOverlayOptions() {
        composeRule.onNodeWithText("描边粗细").assertIsDisplayed()
        composeRule.onNodeWithText("悬浮窗歌词行数").assertIsDisplayed()
        composeRule.onNodeWithText("显示歌词翻译").assertIsDisplayed()
    }
}
