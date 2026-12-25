package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.IBinder
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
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
    private var service: SessionService? = null
    private var bound = false
    private var warning: AlertDialog? = null
    private var browser: CommandDialog? = null
    private val shells get() = service?.shells.orEmpty()
    private var current: Shell? = null
    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            if (!bound || isFinishing) return
            service = (binder as SessionService.LocalBinder).service.also {
                it.observer = ::onFrame
                it.onReady = ::connect
            }
            connect()
        }
        override fun onServiceDisconnected(name: ComponentName) {
            disconnect()
        }
    }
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
        top.addView(key("Registro") { showCommands() }.apply {
            setTextColor(mint)
            textSize = 13f
        })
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
                if (current == null) connect()
                else {
                    shells.forEach { it.send(rows = h, cols = w) }
                    service?.snapshot()
                }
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

    override fun onStart() {
        super.onStart()
        bound = bindService(Intent(this, SessionService::class.java), connection, BIND_AUTO_CREATE)
        if (!bound) status.text = "No se pudo conectar al servicio"
    }

    override fun onStop() {
        disconnect()
        if (bound) unbindService(connection)
        bound = false
        super.onStop()
    }

    private fun disconnect() {
        browser?.dismiss()
        browser = null
        warning?.dismiss()
        warning = null
        service?.onReady = null
        service?.observer = null
        service = null
        current = null
        tabs.removeAllViews()
        terminal.frame = null
        status.setOnClickListener(null)
        status.text = "Conectando…"
    }

    private fun connect() {
        val owner = service ?: return
        if (!owner.ready || isFinishing || terminal.width == 0 || terminal.height == 0 || warning != null) return
        if (owner.interrupted > 0) {
            fun recover(restore: Boolean) {
                warning = null
                if (!isFinishing && service === owner && owner.interrupted > 0) {
                    activate(owner.recover(terminal.rows, terminal.cols, restore))
                }
            }
            val count = owner.resumable.size
            val message = buildString {
                append(when (count) {
                    0 -> "La sesión anterior terminó de forma inesperada."
                    1 -> "Se puede abrir una shell nueva en la última carpeta guardada."
                    else -> "Se pueden abrir $count shells nuevas en sus últimas carpetas guardadas."
                })
                append(" No se repetirán comandos.")
                for (entry in owner.saved) {
                    append("\n\nsh ").append(entry.id).append("  ·  ")
                    when (entry.result) {
                        null -> {
                            val folder = entry.folder?.substringAfterLast('/')?.ifEmpty { "HOME" } ?: "HOME"
                            append(folder.filterNot { it.isISOControl() }.take(32))
                        }
                        -1 -> append("Error anterior")
                        else -> append("Salida ").append(entry.result)
                    }
                }
            }
            val dialog = AlertDialog.Builder(this)
                .setTitle("Sesiones interrumpidas")
                .setMessage(message)
                .setCancelable(false)
                .setNegativeButton("Salir") { _, _ -> finish() }
            if (count > 0) {
                dialog.setNeutralButton("Desde cero") { _, _ -> recover(false) }
                    .setPositiveButton("Restaurar") { _, _ -> recover(true) }
            } else {
                dialog.setPositiveButton("Abrir shell nueva") { _, _ -> recover(false) }
            }
            warning = dialog.show()
            return
        }
        shells.forEach { it.send(rows = terminal.rows, cols = terminal.cols) }
        val previous = owner.selected ?: shells.lastOrNull()
        if (previous == null) addShell() else activate(previous)
    }

    private fun onFrame(tab: Shell?) {
        if (tab == null) {
            finishAndRemoveTask()
            return
        }
        if (tab === current) {
            terminal.frame = tab.frame
            updateStatus()
        }
        if (tab.finished) refreshTabs()
    }

    private fun showCommands() {
        val owner = service ?: return
        if (!owner.ready || isFinishing || warning != null) return
        browser = CommandDialog(this, owner) { mode ->
            if (service === owner) addShell(mode)
        }.also { it.show() }
    }

    private fun addShell(mode: TabMode = TabMode.NORMAL) {
        val owner = service ?: return
        if (!owner.ready || owner.interrupted > 0 || isFinishing) return
        if (shells.size >= 6) { note("Cierra una pestaña antes de abrir otra"); return }
        activate(owner.open(terminal.rows, terminal.cols, mode = mode))
    }

    private fun activate(shell: Shell) {
        if (shell !in shells) return
        service?.selected = shell
        current = shell
        terminal.privateTab = shell.mode == TabMode.PRIVATE
        if (terminal.privateTab) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        terminal.frame = shell.frame
        terminal.requestFocus()
        refreshTabs()
        updateStatus()
    }

    private fun refreshTabs() {
        tabs.removeAllViews()
        for (shell in shells) {
            val selected = current === shell
            val name = when {
                shell.finished -> "Fin"
                shell.mode == TabMode.RECORDED -> "Hist"
                shell.mode == TabMode.PRIVATE -> "Priv"
                else -> "sh"
            }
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
        val result = tab.last
        status.setTextColor(when {
            tab.error != null || (result?.code ?: 0) > 0 -> Color.rgb(255,150,156)
            result?.code == 0 -> mint
            else -> muted
        })
        status.text = tab.error ?: when {
            frame == null -> "Iniciando /system/bin/sh…"
            frame.exit >= 0 && result != null && result.signal > 0 -> "Salida ${frame.exit} · Señal ${result.signal}"
            frame.exit >= 0 -> "Salida ${frame.exit}  ·  Pulsa ＋ para otra shell"
            frame.offset > 0 -> "Historial  ↑ ${frame.offset}   ·   Toca aquí para volver"
            result != null -> result.detail
            tab.mode == TabMode.PRIVATE -> "Privada · sin registro ni recuperación"
            tab.mode == TabMode.RECORDED -> "Historial activo · se guardan los comandos"
            else -> "sh   ·   ${terminal.cols}×${terminal.rows}   ·   ${Build.SUPPORTED_ABIS.first()}   ·   UTF-8"
        }
        status.setOnClickListener {
            if ((frame?.offset ?: 0) > 0) tab.send(scroll = -2000)
            else if (result != null && tab.mode != TabMode.PRIVATE) {
                AlertDialog.Builder(this).setTitle(result.detail)
                    .setMessage(result.directory.ifEmpty { "Carpeta desconocida" })
                    .setPositiveButton("Cerrar",null).show()
            }
        }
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
        val confirm = AlertDialog.Builder(this).setTitle("Pegar en sh ${target.id}")
            .setMessage("Las líneas pueden ejecutar comandos.\n\n$text")
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Pegar") { _, _ ->
                if (target === current) {
                    val data = text.replace("\r\n", "\n").replace('\n', '\r')
                    send(if ((target.frame?.modes ?: 0) and 4 != 0) "\u001b[200~$data\u001b[201~" else data)
                }
            }.create()
        if (terminal.privateTab) confirm.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        confirm.show()
    }

    private fun selectOutput() {
        if (terminal.privateTab) { note("Copia desactivada en pestañas privadas"); return }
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
                        service?.close(tab)
                        if (shells.isEmpty()) finish() else activate(shells.last())
                    }.show()
                true
            }
            menu.add("Diagnóstico PTY").setOnMenuItemClickListener {
                startActivity(Intent(this@MainActivity, DiagnosticActivity::class.java))
                true
            }
            menu.add("Desconectar").setOnMenuItemClickListener {
                finishAndRemoveTask()
                true
            }
            menu.add("Detener sesiones").setOnMenuItemClickListener {
                AlertDialog.Builder(this@MainActivity).setTitle("Detener sesiones")
                    .setMessage("Se cerrarán todas las shells y sus tareas en primer plano.")
                    .setNegativeButton("Cancelar", null)
                    .setPositiveButton("Detener") { _, _ -> service?.stopSessions() }.show()
                true
            }
            if (Build.VERSION.SDK_INT >= 33 &&
                checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                menu.add("Permitir notificaciones").setOnMenuItemClickListener {
                    requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 1)
                    true
                }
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
}
