package com.spotlyrics.android.platform

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.IBinder
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.spotlyrics.android.MainActivity
import com.spotlyrics.android.R
import com.spotlyrics.android.SpotLyricsApp
import com.spotlyrics.android.core.PlaybackSynchronizer
import com.spotlyrics.android.core.trackKey
import com.spotlyrics.android.data.AppSettings
import com.spotlyrics.android.model.LyricsResult
import com.spotlyrics.android.model.PlaybackState
import com.spotlyrics.android.model.TrackInfo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class LyricsOverlayService : Service() {
    private lateinit var app: SpotLyricsApp
    private lateinit var windowManager: WindowManager
    private lateinit var media: SpotifyMediaController
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val synchronizer = PlaybackSynchronizer()
    private var settings = AppSettings()
    private var root: LinearLayout? = null
    private var currentText: TextView? = null
    private var currentTranslation: TextView? = null
    private var nextText: TextView? = null
    private var nextTranslation: TextView? = null
    private var lockButton: Button? = null
    private var layoutParams: WindowManager.LayoutParams? = null
    private var lyrics = LyricsResult()
    private var translations: Map<Long, String> = emptyMap()
    private var currentTrack = TrackInfo()
    private var loadedTranslationSource = "user"
    private var loadJob: Job? = null

    override fun onCreate() {
        super.onCreate()
        app = application as SpotLyricsApp
        windowManager = getSystemService(WindowManager::class.java)
        media = SpotifyMediaController(this)
        createChannel()
        startForeground(NOTIFICATION_ID, notification("正在等待 Spotify"))
        scope.launch {
            app.settingsRepository.settings.collectLatest {
                val sourceChanged = loadedTranslationSource != it.translationSource
                settings = it
                if (sourceChanged && !currentTrack.isEmpty) {
                    loadedTranslationSource = it.translationSource
                    translations = app.translationRepository.load(currentTrack, it.translationSource)
                }
                applyAppearance()
                updateWindowFlags()
            }
        }
        scope.launch {
            while (true) {
                tick()
                delay(100)
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action ?: ACTION_START) {
            ACTION_START, ACTION_SHOW -> showOverlay()
            ACTION_HIDE -> hideOverlay()
            ACTION_UNLOCK -> scope.launch { app.settingsRepository.setOverlayState(locked = false) }
            ACTION_PREVIOUS -> media.previous()
            ACTION_TOGGLE -> media.toggle()
            ACTION_NEXT -> media.next()
            ACTION_STOP -> stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        removeOverlay()
        app.updateRuntime { it.copy(running = false, overlayVisible = false, status = "悬浮歌词已停止") }
        scope.cancel()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun tick() {
        val snapshot = media.snapshot()
        if (snapshot.track != currentTrack) {
            currentTrack = snapshot.track
            lyrics = LyricsResult()
            translations = emptyMap()
            loadJob?.cancel()
            if (!currentTrack.isEmpty) {
                val expectedKey = trackKey(currentTrack)
                loadJob = scope.launch {
                    val loadedLyrics = app.lyricsRepository.get(currentTrack)
                    val loadedTranslations = app.translationRepository.load(currentTrack, settings.translationSource)
                    if (trackKey(currentTrack) == expectedKey) {
                        lyrics = loadedLyrics
                        translations = loadedTranslations
                        loadedTranslationSource = settings.translationSource
                    }
                }
            }
        }
        val position = synchronizer.positionMs(snapshot, SystemClock.elapsedRealtime(), settings.lyricsOffsetMs.toLong())
        val index = synchronizer.currentIndex(lyrics.lines, position)
        val pair = synchronizer.currentAndNext(lyrics.lines, position)
        val current = when {
            snapshot.track.isEmpty && snapshot.spotifyAvailable -> "Spotify 当前没有播放歌曲"
            snapshot.track.isEmpty -> "正在等待 Spotify 播放..."
            lyrics.instrumental -> snapshot.track.displayName
            pair.first.isNotBlank() -> pair.first
            else -> snapshot.track.displayName
        }
        val next = when {
            snapshot.track.isEmpty && snapshot.spotifyAvailable -> "播放歌曲后将自动加载歌词"
            snapshot.track.isEmpty -> "请启动 Spotify 并播放一首歌曲"
            lyrics.instrumental -> "纯音乐"
            lyrics.lines.isEmpty() -> "正在查找或未找到同步歌词"
            else -> pair.second
        }
        val currentLine = lyrics.lines.getOrNull(index)
        val nextLine = lyrics.lines.getOrNull(index + 1)
        val currentTranslated = currentLine?.let { translations[it.timeMs] }.orEmpty()
        val nextTranslated = nextLine?.let { translations[it.timeMs] }.orEmpty()
        currentText?.text = current
        nextText?.text = next
        currentTranslation?.apply { text = currentTranslated; visibility = if (settings.showTranslations && translations.isNotEmpty()) View.VISIBLE else View.GONE }
        nextTranslation?.apply { text = nextTranslated; visibility = if (settings.showTranslations && settings.overlayLineCount == 2 && translations.isNotEmpty()) View.VISIBLE else View.GONE }
        nextText?.visibility = if (settings.overlayLineCount == 2) View.VISIBLE else View.GONE
        val status = if (snapshot.track.isEmpty) current else snapshot.track.displayName
        app.updateRuntime {
            it.copy(
                running = true,
                overlayVisible = root != null,
                overlayLocked = settings.overlayLocked,
                status = status,
                track = snapshot.track,
                lyrics = lyrics,
                translations = translations,
                currentLine = current,
                currentTranslation = currentTranslated,
                nextLine = next,
                nextTranslation = nextTranslated,
            )
        }
        if (SystemClock.elapsedRealtime() % 1000 < 100) {
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(status))
        }
    }

    private fun showOverlay() {
        if (!Settings.canDrawOverlays(this) || root != null) return
        val view = buildOverlay()
        val screenWidth = resources.displayMetrics.widthPixels
        val params = WindowManager.LayoutParams(
            (screenWidth * settings.overlayWidthPercent / 100f).toInt().coerceIn(dp(320), screenWidth),
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = settings.overlayX.coerceIn(0, (screenWidth - width).coerceAtLeast(0))
            y = settings.overlayY.coerceAtLeast(0)
        }
        root = view
        layoutParams = params
        windowManager.addView(view, params)
        scope.launch { app.settingsRepository.setOverlayState(visible = true) }
        applyAppearance()
        updateWindowFlags()
    }

    private fun hideOverlay() {
        removeOverlay()
        scope.launch { app.settingsRepository.setOverlayState(visible = false) }
    }

    private fun removeOverlay() {
        root?.let { runCatching { windowManager.removeView(it) } }
        root = null
        layoutParams = null
    }

    private fun buildOverlay(): LinearLayout {
        fun textView(size: Float) = TextView(this).apply {
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
            textSize = size
            setPadding(dp(8), dp(2), dp(8), dp(2))
        }
        currentText = textView(28f)
        currentTranslation = textView(20f)
        nextText = textView(21f)
        nextTranslation = textView(20f)
        lockButton = Button(this).apply {
            text = "锁"
            textSize = 12f
            minWidth = 0
            minimumWidth = 0
            minHeight = 0
            minimumHeight = 0
            setPadding(0, 0, 0, 0)
            setTextColor(Color.WHITE)
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.argb(105, 35, 39, 48))
                setStroke(dp(1), Color.argb(75, 255, 255, 255))
            }
            setOnClickListener {
                scope.launch { app.settingsRepository.setOverlayState(locked = true) }
            }
        }
        val currentRow = LinearLayout(this).apply {
            gravity = Gravity.CENTER
            orientation = LinearLayout.HORIZONTAL
            addView(currentText, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            addView(lockButton, LinearLayout.LayoutParams(dp(38), dp(38)).apply {
                marginStart = dp(4)
            })
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(10), dp(7), dp(10), dp(7))
            background = GradientDrawable().apply {
                cornerRadius = dp(18).toFloat()
                setColor(Color.argb(255, 10, 12, 17))
                setStroke(dp(1), Color.argb(55, 255, 255, 255))
            }
            addView(currentRow, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            addView(currentTranslation)
            addView(nextText)
            addView(nextTranslation)
            setOnTouchListener(DragTouchListener())
        }
    }

    private fun applyAppearance() {
        val colors = THEMES[settings.colorTheme] ?: THEMES.getValue("yellow")
        val sizes = SIZES[settings.fontSize] ?: SIZES.getValue("large")
        val family = when (settings.fontFamily) {
            "serif" -> Typeface.SERIF
            "monospace" -> Typeface.MONOSPACE
            else -> Typeface.SANS_SERIF
        }
        val outline = OUTLINES[settings.outlineColor] ?: Color.BLACK
        listOf(currentText to sizes.first, currentTranslation to sizes.second, nextText to sizes.second, nextTranslation to sizes.second).forEachIndexed { index, pair ->
            pair.first?.apply {
                setTextColor(if (index < 2) colors.first else colors.second)
                textSize = pair.second
                typeface = if (Build.VERSION.SDK_INT >= 28) {
                    Typeface.create(family, settings.fontWeight, settings.fontItalic)
                } else {
                    Typeface.create(family, if (settings.fontWeight >= 600) {
                        if (settings.fontItalic) Typeface.BOLD_ITALIC else Typeface.BOLD
                    } else if (settings.fontItalic) Typeface.ITALIC else Typeface.NORMAL)
                }
                setShadowLayer(settings.outlineWidth.toFloat(), 0f, 0f, outline)
            }
        }
        currentTranslation?.visibility = if (settings.showTranslations && translations.isNotEmpty()) View.VISIBLE else View.GONE
        nextText?.visibility = if (settings.overlayLineCount == 2) View.VISIBLE else View.GONE
        nextTranslation?.visibility = if (settings.showTranslations && settings.overlayLineCount == 2 && translations.isNotEmpty()) View.VISIBLE else View.GONE
        layoutParams?.let { params ->
            val screenWidth = resources.displayMetrics.widthPixels
            params.width = (screenWidth * settings.overlayWidthPercent / 100f).toInt().coerceIn(dp(320), screenWidth)
            params.x = params.x.coerceIn(0, (screenWidth - params.width).coerceAtLeast(0))
            root?.let { runCatching { windowManager.updateViewLayout(it, params) } }
        }
    }

    private fun updateWindowFlags() {
        lockButton?.visibility = if (settings.overlayLocked) View.GONE else View.VISIBLE
        root?.background = overlayBackground(settings.overlayLocked)
        val params = layoutParams ?: return
        params.flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
            if (settings.overlayLocked) WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE else 0
        root?.let { runCatching { windowManager.updateViewLayout(it, params) } }
    }

    private fun overlayBackground(locked: Boolean) = GradientDrawable().apply {
        cornerRadius = dp(18).toFloat()
        if (locked) {
            setColor(Color.TRANSPARENT)
            setStroke(0, Color.TRANSPARENT)
        } else {
            setColor(Color.argb(255, 10, 12, 17))
            setStroke(dp(1), Color.argb(55, 255, 255, 255))
        }
    }

    private inner class DragTouchListener : View.OnTouchListener {
        private var startX = 0
        private var startY = 0
        private var downX = 0f
        private var downY = 0f
        override fun onTouch(view: View, event: MotionEvent): Boolean {
            if (settings.overlayLocked) return false
            val params = layoutParams ?: return false
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    startX = params.x
                    startY = params.y
                    downX = event.rawX
                    downY = event.rawY
                }
                MotionEvent.ACTION_MOVE -> {
                    params.x = (startX + event.rawX - downX).toInt()
                    params.y = (startY + event.rawY - downY).toInt()
                    windowManager.updateViewLayout(view, params)
                }
                MotionEvent.ACTION_UP -> {
                    view.performClick()
                    scope.launch { app.settingsRepository.setOverlayState(x = params.x, y = params.y) }
                }
            }
            return true
        }
    }

    private fun createChannel() {
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "SpotLyrics 悬浮歌词", NotificationManager.IMPORTANCE_LOW)
        )
    }

    private fun notification(status: String): Notification {
        fun actionIntent(action: String, code: Int) = PendingIntent.getService(
            this, code, Intent(this, LyricsOverlayService::class.java).setAction(action),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val content = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("SpotLyrics")
            .setContentText(status)
            .setContentIntent(content)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .addAction(R.drawable.ic_notification, "上一首", actionIntent(ACTION_PREVIOUS, 1))
            .addAction(R.drawable.ic_notification, "播放暂停", actionIntent(ACTION_TOGGLE, 2))
            .addAction(R.drawable.ic_notification, if (settings.overlayLocked) "解锁" else "隐藏", actionIntent(if (settings.overlayLocked) ACTION_UNLOCK else ACTION_HIDE, 3))
            .addAction(R.drawable.ic_notification, "停止", actionIntent(ACTION_STOP, 4))
            .build()
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    companion object {
        private const val CHANNEL_ID = "spotlyrics_overlay"
        private const val NOTIFICATION_ID = 1001
        const val ACTION_START = "com.spotlyrics.action.START"
        const val ACTION_SHOW = "com.spotlyrics.action.SHOW"
        const val ACTION_HIDE = "com.spotlyrics.action.HIDE"
        const val ACTION_UNLOCK = "com.spotlyrics.action.UNLOCK"
        const val ACTION_PREVIOUS = "com.spotlyrics.action.PREVIOUS"
        const val ACTION_TOGGLE = "com.spotlyrics.action.TOGGLE"
        const val ACTION_NEXT = "com.spotlyrics.action.NEXT"
        const val ACTION_STOP = "com.spotlyrics.action.STOP"
        private val THEMES = mapOf(
            "yellow" to (Color.rgb(255, 213, 74) to Color.rgb(214, 170, 50)),
            "green" to (Color.rgb(91, 227, 140) to Color.rgb(66, 169, 104)),
            "cyan" to (Color.rgb(98, 216, 255) to Color.rgb(63, 157, 189)),
            "pink" to (Color.rgb(255, 143, 203) to Color.rgb(191, 101, 152)),
            "orange" to (Color.rgb(255, 170, 69) to Color.rgb(217, 122, 37)),
            "purple" to (Color.rgb(196, 155, 255) to Color.rgb(141, 107, 196)),
            "red" to (Color.rgb(255, 123, 123) to Color.rgb(198, 82, 82)),
            "lime" to (Color.rgb(185, 244, 93) to Color.rgb(121, 174, 57)),
            "blue" to (Color.rgb(124, 174, 255) to Color.rgb(82, 124, 194)),
            "white" to (Color.rgb(255, 248, 232) to Color.rgb(201, 194, 181)),
            "deep_gold" to (Color.rgb(184, 134, 11) to Color.rgb(212, 167, 44)),
            "deep_blue" to (Color.rgb(36, 84, 166) to Color.rgb(78, 121, 199)),
            "ink_green" to (Color.rgb(23, 107, 74) to Color.rgb(62, 145, 112)),
            "wine_red" to (Color.rgb(139, 39, 66) to Color.rgb(176, 74, 102)),
            "deep_purple" to (Color.rgb(99, 57, 139) to Color.rgb(138, 94, 174)),
            "copper" to (Color.rgb(154, 87, 47) to Color.rgb(192, 120, 77)),
        )
        private val SIZES = mapOf(
            "extra_small" to (14f to 11f),
            "small" to (18f to 14f),
            "comfortable" to (24f to 18f),
            "large" to (30f to 22f),
            "extra_large" to (38f to 27f),
            "huge" to (46f to 32f),
        )
        private val OUTLINES = mapOf("black" to Color.BLACK, "dark_gray" to Color.DKGRAY, "white" to Color.WHITE, "green" to Color.rgb(21, 138, 75), "blue" to Color.rgb(36, 94, 173), "purple" to Color.rgb(112, 64, 160), "red" to Color.rgb(156, 48, 48))

        fun command(context: Context, action: String) {
            val intent = Intent(context, LyricsOverlayService::class.java).setAction(action)
            if (action == ACTION_START || action == ACTION_SHOW) ContextCompat.startForegroundService(context, intent) else context.startService(intent)
        }
    }
}
