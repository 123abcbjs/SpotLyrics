package com.spotlyrics.android.platform

import android.content.ComponentName
import android.content.Context
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.os.SystemClock
import com.spotlyrics.android.model.PlaybackSnapshot
import com.spotlyrics.android.model.PlaybackState
import com.spotlyrics.android.model.TrackInfo

class SpotifyMediaController(context: Context) {
    private val manager = context.getSystemService(MediaSessionManager::class.java)
    private val listenerComponent = ComponentName(context, SpotifyNotificationListener::class.java)
    private var controller: MediaController? = null

    fun snapshot(): PlaybackSnapshot {
        val spotify = activeController()
            ?: return PlaybackSnapshot(capturedElapsedMs = SystemClock.elapsedRealtime())
        val metadata = spotify.metadata
        val state = spotify.playbackState
        val track = TrackInfo(
            title = metadata?.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty(),
            artist = metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST).orEmpty(),
            album = metadata?.getString(MediaMetadata.METADATA_KEY_ALBUM).orEmpty(),
            durationMs = metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0,
        )
        val mapped = when (state?.state) {
            android.media.session.PlaybackState.STATE_PLAYING,
            android.media.session.PlaybackState.STATE_BUFFERING -> PlaybackState.PLAYING
            android.media.session.PlaybackState.STATE_PAUSED -> PlaybackState.PAUSED
            else -> PlaybackState.STOPPED
        }
        return PlaybackSnapshot(
            track = track,
            positionMs = state?.position?.coerceAtLeast(0) ?: 0,
            state = mapped,
            capturedElapsedMs = state?.lastPositionUpdateTime?.takeIf { it > 0 } ?: SystemClock.elapsedRealtime(),
            spotifyAvailable = true,
        )
    }

    fun previous() = activeController()?.transportControls?.skipToPrevious()
    fun next() = activeController()?.transportControls?.skipToNext()
    fun toggle() {
        val current = activeController() ?: return
        if (current.playbackState?.state == android.media.session.PlaybackState.STATE_PLAYING) {
            current.transportControls.pause()
        } else {
            current.transportControls.play()
        }
    }

    private fun activeController(): MediaController? {
        controller?.takeIf { it.packageName == SPOTIFY_PACKAGE }?.let { cached ->
            val stillActive = runCatching { manager.getActiveSessions(listenerComponent).any { it.sessionToken == cached.sessionToken } }.getOrDefault(false)
            if (stillActive) return cached
        }
        controller = runCatching {
            manager.getActiveSessions(listenerComponent).firstOrNull { it.packageName == SPOTIFY_PACKAGE }
        }.getOrNull()
        return controller
    }

    companion object {
        const val SPOTIFY_PACKAGE = "com.spotify.music"
    }
}
