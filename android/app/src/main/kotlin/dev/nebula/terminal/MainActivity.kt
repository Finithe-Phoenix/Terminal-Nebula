package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowInsets
import android.widget.*

class MainActivity : Activity() {
    private val ink = Color.rgb(11, 14, 28)
    private val panel = Color.rgb(21, 25, 45)
    private val mint = Color.rgb(87, 230, 195)
    private val violet = Color.rgb(179, 159, 255)
    private val muted = Color.rgb(171, 182, 211)
    private lateinit var terminal: TerminalView
    private lateinit var tabs: LinearLayout
    private lateinit var status: TextView
    private val shells = mutableListOf<Shell>()
    private var current: Shell? = null
    private var serial = 0
    private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()
    private fun row() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
    private fun label(s: String, size: Float = 14f, color: Int = muted) = TextView(this).apply {
        text = s
        textSize = size
        typeface = Typeface.MONOSPACE
        gravity = Gravity.CENTER
        setTextColor(color)
    }
    private fun key(s: String, action: () -> Unit) = label(s, 14f, Color.WHITE).apply {
        minWidth = dp(44)
        minHeight = dp(46)
        setPadding(dp(9), 0, dp(9), 0)
        setOnClickListener { action() }
        // The terminal must remain the only keyboard target on a resize.
        isFocusable = false
    }
    private fun note(text: String) = Toast.makeText(this, text, Toast.LENGTH_SHORT).show()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(ink)
            setOnApplyWindowInsetsListener { view, insets ->
                if (Build.VERSION.SDK_INT >= 30) {
                    val v = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
                    view.setPadding(v.left, v.top, v.right, v.bottom)
                } else {
                    @Suppress("DEPRECATION")
                    view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                        insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
                }
                insets
            }
        }
        if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false)
        val top = row()
        top.setPadding(dp(14), 0, dp(4), 0)
        top.addView(label(">_", 20f, mint))
        top.addView(label(" Nebula", 18f, Color.WHITE).apply {
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        }, LinearLayout.LayoutParams(0, -2, 1f))
        top.addView(label("● local", 12f, mint))
        top.addView(key("＋") { addShell() }.apply { contentDescription = "Nueva pestaña" })
        top.addView(key("⋮") { menu(top.getChildAt(top.childCount - 1)) }.apply {
            contentDescription = "Opciones"
            textSize = 21f
        })
        root.addView(top)
        tabs = row()
        val strip = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            setPadding(dp(10), 0, dp(10), dp(5))
            addView(tabs)
        }
        root.addView(strip)
        terminal = TerminalView(this).apply {
            output = { send(it) }
            paste = { confirmPaste(it) }
            copy = { selectOutput() }
            scroll = { current?.send(scroll = it) }
            resize = { h, w ->
                if (serial == 0) addShell()
                else shells.forEach { it.send(rows = h, cols = w) }
                updateStatus()
                if (!hasFocus()) post { requestFocus() }
            }
        }
        root.addView(terminal, LinearLayout.LayoutParams(-1, 0, 1f).apply {
            setMargins(dp(13), dp(8), dp(13), 0)
        })
        status = label("", 11f).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), 0, 0, 0) }
        root.addView(status, -1, dp(25))
        val tools = row().apply {
            addView(key("ESC") { send("\u001b") })
            addView(key("TAB") { send("\t") })
            addView(key("^C") { send("\u0003") }.apply { setTextColor(mint) })
            addView(key("^D") { send("\u0004") })
            for ((icon, dir) in listOf("←" to "D", "↑" to "A", "↓" to "B", "→" to "C")) {
                addView(key(icon) { terminal.arrow(dir) })
            }
            addView(key("Pegar") { confirmPaste(null) }.apply { setTextColor(violet) })
        }
        root.addView(HorizontalScrollView(this).apply {
            setBackgroundColor(panel)
            isHorizontalScrollBarEnabled = false
            addView(tools)
        }, -1, -2)
        root.addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
            val compact = v.height - v.paddingTop - v.paddingBottom < dp(265)
            val height = if (compact) dp(32) else dp(46)
            if (top.layoutParams.height != height) {
                top.post { top.layoutParams = top.layoutParams.apply { this.height = height } }
            }
        }
        setContentView(root)
        terminal.requestFocus()
    }

    private fun addShell() {
        if (shells.size >= 6) { note("Cierra una pestaña antes de abrir otra"); return }
        val shell = Shell(++serial, filesDir.canonicalPath, terminal.rows, terminal.cols) { tab ->
            if (tab === current) {
                terminal.frame = tab.frame
                updateStatus()
            }
            if (tab.finished && tab in shells) refreshTabs()
        }
        shells.add(shell)
        activate(shell)
    }

    private fun activate(shell: Shell) {
        current = shell
        terminal.frame = shell.frame
        terminal.requestFocus()
        refreshTabs()
        updateStatus()
    }

    private fun refreshTabs() {
        tabs.removeAllViews()
        for (shell in shells) {
            val selected = current === shell
            val name = if (shell.finished) "Fin" else "sh"
            val tab = key("$name  ${shell.id}") { activate(shell) }.apply {
                setTextColor(if (selected) violet else muted)
                setPadding(dp(17), 0, dp(17), 0)
                minHeight = dp(36)
                if (selected) background = GradientDrawable().apply {
                    setColor(Color.rgb(39, 35, 71))
                    cornerRadius = dp(10).toFloat()
                }
            }
            tabs.addView(tab)
            if (selected) tab.post { tab.requestRectangleOnScreen(android.graphics.Rect(0, 0, tab.width, tab.height)) }
        }
    }

    private fun updateStatus() {
        val tab = current ?: return
        val frame = tab.frame
        status.text = tab.error ?: when {
            frame == null -> "Iniciando /system/bin/sh…"
            frame.exit >= 0 -> "Salida ${frame.exit}  ·  Pulsa ＋ para otra shell"
            frame.offset > 0 -> "Historial  ↑ ${frame.offset}   ·   Toca aquí para volver"
            else -> "sh   ·   ${terminal.cols}×${terminal.rows}   ·   ${Build.SUPPORTED_ABIS.first()}   ·   UTF-8"
        }
        status.setOnClickListener { tab.send(scroll = -2000) }
    }

    private fun send(text: String) {
        if (current?.send(text) != true) note("La sesión terminó o la entrada está llena")
    }

    private fun confirmPaste(provided: String?) {
        val text = provided ?: getSystemService(ClipboardManager::class.java).primaryClip
            ?.getItemAt(0)?.text?.toString().orEmpty()
        if (text.isEmpty()) { note("No hay texto para pegar"); return }
        if (text.toByteArray().size > 32000 || text.any { it.isISOControl() && it !in "\t\n\r" }) {
            note("El texto contiene controles o supera los 32 kB"); return
        }
        val target = current ?: return
        AlertDialog.Builder(this).setTitle("Pegar en sh ${target.id}")
            .setMessage("Las líneas pueden ejecutar comandos.\n\n$text")
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Pegar") { _, _ ->
                if (target === current) {
                    val data = text.replace("\r\n", "\n").replace('\n', '\r')
                    send(if ((target.frame?.modes ?: 0) and 4 != 0) "\u001b[200~$data\u001b[201~" else data)
                }
            }.show()
    }

    private fun selectOutput() {
        val text = label(terminal.frame?.visible.orEmpty(), 14f, Color.WHITE).apply {
            setTextIsSelectable(true)
            gravity = Gravity.START
            setPadding(dp(18), dp(12), dp(18), dp(12))
        }
        AlertDialog.Builder(this).setTitle("Seleccionar salida visible")
            .setView(ScrollView(this).apply { addView(text) }).setPositiveButton("Cerrar", null).show()
    }

    private fun menu(anchor: View) {
        PopupMenu(this, anchor).apply {
            menu.add("Pegar").setOnMenuItemClickListener { confirmPaste(null); true }
            menu.add("Seleccionar salida").setOnMenuItemClickListener { selectOutput(); true }
            menu.add("Cerrar pestaña").setOnMenuItemClickListener {
                val tab = current ?: return@setOnMenuItemClickListener true
                AlertDialog.Builder(this@MainActivity).setTitle("Cerrar sh ${tab.id}")
                    .setMessage("La shell y sus tareas en primer plano se detendrán.")
                    .setNegativeButton("Cancelar", null)
                    .setPositiveButton("Cerrar") { _, _ ->
                        tab.send(close = true)
                        shells.remove(tab)
                        if (shells.isEmpty()) finish() else activate(shells.last())
                    }.show()
                true
            }
            menu.add("Diagnóstico PTY").setOnMenuItemClickListener {
                startActivity(Intent(this@MainActivity, DiagnosticActivity::class.java))
                true
            }
            show()
        }
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        // A transient zero-height layout while rotating with the IME up can
        // move focus to a toolbar. Never let Space/Enter operate a tab button.
        if (::terminal.isInitialized && !terminal.hasFocus() &&
            (event.isPrintingKey || event.keyCode == KeyEvent.KEYCODE_ENTER ||
             event.keyCode == KeyEvent.KEYCODE_SPACE || event.keyCode == KeyEvent.KEYCODE_DEL)) {
            terminal.requestFocus()
            if (event.action == KeyEvent.ACTION_UP || terminal.dispatchKeyEvent(event)) return true
        }
        return super.dispatchKeyEvent(event)
    }

    override fun onDestroy() {
        current = null
        shells.forEach { it.send(close = true) }
        shells.clear()
        super.onDestroy()
    }
}
