package com.spotlyrics.android

import android.app.Application
import com.spotlyrics.android.data.LyricsRepository
import com.spotlyrics.android.data.AgentConfigRepository
import com.spotlyrics.android.data.AgentTranslationService
import com.spotlyrics.android.data.SettingsRepository
import com.spotlyrics.android.data.SpotifyAuthRepository
import com.spotlyrics.android.data.SpotifyLibraryRepository
import com.spotlyrics.android.data.TranslationRepository
import com.spotlyrics.android.model.RuntimeState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

class SpotLyricsApp : Application() {
    lateinit var settingsRepository: SettingsRepository
    lateinit var lyricsRepository: LyricsRepository
    lateinit var translationRepository: TranslationRepository
    lateinit var spotifyAuthRepository: SpotifyAuthRepository
    lateinit var libraryRepository: SpotifyLibraryRepository
    lateinit var agentConfigRepository: AgentConfigRepository
    lateinit var agentTranslationService: AgentTranslationService

    private val mutableRuntimeState = MutableStateFlow(RuntimeState())
    val runtimeState = mutableRuntimeState.asStateFlow()

    override fun onCreate() {
        super.onCreate()
        settingsRepository = SettingsRepository(this)
        lyricsRepository = LyricsRepository(this)
        translationRepository = TranslationRepository(this)
        spotifyAuthRepository = SpotifyAuthRepository(this)
        libraryRepository = SpotifyLibraryRepository(this, spotifyAuthRepository)
        agentConfigRepository = AgentConfigRepository(this)
        agentTranslationService = AgentTranslationService()
    }

    fun updateRuntime(transform: (RuntimeState) -> RuntimeState) {
        mutableRuntimeState.value = transform(mutableRuntimeState.value)
    }
}
