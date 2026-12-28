package dev.nebula.terminal

import android.app.Activity
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.widget.*
import java.util.UUID
import kotlin.concurrent.thread

internal class NativeBridge {
    init { System.loadLibrary("neb_core") }
    external fun preflight(libraries: String)
    external fun probe(dir: String, token: String): String
    external fun remote(fd: Int, rows: Int, cols: Int)
    external fun open(dir: String, libraries: String, cwd: String, rows: Int, cols: Int, mode: Int)
    external fun backup(root: String, request: String, password: ByteArray, fd: Int): String
    external fun files(root: String, request: String, fd: Int, progress: FileTransfer?): String
    external fun workspace(dir: String, action: String, name: String, data: String): String
    external fun openPane(dir: String, libraries: String, pane: String, rows: Int, cols: Int)
    external fun event(): String?
    external fun compact(): Long
    external fun search(query: String, older: Boolean): ByteArray?
    external fun inputRoom(): Int
    external fun step(input: ByteArray, rows: Int, cols: Int, scroll: Int, wake: Int): ByteArray?
    external fun directory(): String?
    external fun close()
}

class DiagnosticActivity : Activity() {
    private val mint = Color.rgb(87, 230, 195)
    private val lilac = Color.rgb(174, 159, 255)
    private val muted = Color.rgb(175, 184, 210)
    private val ink = Color.rgb(11, 14, 28)
    private lateinit var titleLine: TextView
    private lateinit var detail: TextView
    private lateinit var progress: ProgressBar
    private lateinit var retry: Button
    @Volatile private var disposed = false

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun LinearLayout.label(value: String, size: Float, color: Int, gap: Int = 12) =
        TextView(context).apply {
            text = value
            textSize = size
            typeface = Typeface.MONOSPACE
            setTextColor(color)
            setPadding(0, dp(gap), 0, 0)
            addView(this)
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = ScrollView(this).apply {
            preferSmoothMotion()
            setBackgroundColor(ink)
            isFillViewport = true
            setOnApplyWindowInsetsListener { v, insets ->
                @Suppress("DEPRECATION")
                v.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
                insets
            }
        }
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(24), dp(32), dp(24), dp(32))
        }
        val width = minOf(resources.displayMetrics.widthPixels, dp(620))
        root.addView(body, FrameLayout.LayoutParams(width, -2, Gravity.CENTER_HORIZONTAL))
        body.label(">_   NEBULA   /   LAB", 15f, mint, 0)
        body.label("Motor de terminal", 27f, Color.WHITE, 22).setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        body.label("Android ${Build.VERSION.RELEASE}  ·  ${Build.SUPPORTED_ABIS.first()}", 14f, muted)
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(20), dp(20), dp(24))
            background = GradientDrawable().apply {
                setColor(Color.rgb(22, 26, 47))
                cornerRadius = dp(18).toFloat()
            }
        }
        body.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(28) })
        card.label("RUST  /  JNI  /  PTY", 13f, lilac, 0)
        titleLine = card.label("", 19f, mint, 20)
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 20
            progressTintList = android.content.res.ColorStateList.valueOf(mint)
        }
        card.addView(progress, LinearLayout.LayoutParams(-1, dp(20)).apply { topMargin = dp(8) })
        detail = card.label("", 14f, Color.WHITE)
        body.label("Cada ciclo abre /system/bin/sh en una terminal privada, comprueba la respuesta y cierra el proceso. La salida 17 es intencional.", 14f, muted, 22)
        retry = Button(this).apply {
            text = "Repetir diagnóstico"
            isAllCaps = false
            setTextColor(ink)
            backgroundTintList = android.content.res.ColorStateList.valueOf(lilac)
            setOnClickListener { runDiagnostics() }
        }
        body.addView(retry, LinearLayout.LayoutParams(-1, dp(56)).apply { topMargin = dp(24) })
        setContentView(root)
        runDiagnostics()
    }

    override fun onDestroy() {
        disposed = true
        super.onDestroy()
    }

    private fun runDiagnostics() {
        retry.isEnabled = false
        titleLine.text = "Iniciando…"
        titleLine.setTextColor(mint)
        progress.progress = 0
        detail.text = "Cargando biblioteca nativa"
        val dir = filesDir.canonicalPath
        thread(name = "nebula-probe") {
            var completed = 0
            val result = runCatching {
                val bridge = NativeBridge()
                var last = ""
                repeat(20) {
                    if (disposed) return@thread
                    val token = UUID.randomUUID().toString().replace("-", "")
                    last = bridge.probe(dir, token)
                    check(last.startsWith("OK ")) { last }
                    val count = ++completed
                    runOnUiThread {
                        if (!disposed) {
                            progress.progress = count
                            titleLine.text = "Ciclo $count de 20"
                        }
                    }
                }
                last
            }
            runOnUiThread {
                if (!disposed) {
                    retry.isEnabled = true
                    result.onSuccess {
                        titleLine.text = "20/20 · PTY OK"
                        detail.text = "$it\nDirectorio privado verificado"
                    }.onFailure {
                        titleLine.text = "Fallo en ciclo ${completed + 1}"
                        titleLine.setTextColor(Color.rgb(255, 153, 157))
                        detail.text = it.message ?: it.javaClass.simpleName
                    }
                }
            }
        }
    }
}
