package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.IBinder
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.view.WindowInsetsController
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.*

class MainActivity : Activity() {
    private lateinit var appearance: Appearance
    private val colors get() = appearance.palette
    private val ink get() = colors.background
    private val panel get() = colors.panel
    private val mint get() = colors.good
    private val violet get() = colors.accent
    private val muted get() = colors.muted
    private lateinit var root: LinearLayout
    private lateinit var top: LinearLayout
    private lateinit var tools: LinearLayout
    private lateinit var strip: HorizontalScrollView
    private lateinit var toolStrip: HorizontalScrollView
    private var settings: AppearanceDialog? = null
    private lateinit var grid: PanelGrid
    private val terminal get() = grid.focused
    private lateinit var tabs: LinearLayout
    private lateinit var status: TextView
    private var service: SessionService? = null
    private var bound = false
    private var options: AlertDialog? = null
    private var outputSearch: AlertDialog? = null
    private var picker: AlertDialog? = null
    private var warning: AlertDialog? = null
    private var browser: CommandDialog? = null
    private val ssh by lazy {
        SshDialog(this) { profile ->
            val owner = service
            if (owner != null && owner.ready && owner.interrupted == 0 && !isFinishing) {
                if (!owner.canOpen(1)) note("Límite de $MAX_TABS pestañas. Cierra una para continuar.")
                else activate(owner.open(terminal.rows, terminal.cols, mode = TabMode.PRIVATE, remote = profile))
            }
        }
    }
    private val projects by lazy {
        Projects(this, { service }) { owner, spec, run ->
            activate(owner.openProject(spec, run, terminal.rows, terminal.cols))
        }
    }
    private val shells get() = service?.shells.orEmpty()
    private var current: Shell? = null
    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            if (!bound || isFinishing) return
            service = (binder as SessionService.LocalBinder).service.also {
                it.observer = ::onFrame
                it.onReady = ::connect
                it.onProject = { name ->
                    if (hasWindowFocus() && !isFinishing) projects.review(name)
                }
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
    private fun controlBackground(color: Int, radius: Int) =
        keycap(color, (application as NebulaApplication).keyRadius(radius))

    private fun key(s: String, fill: Int? = Color.TRANSPARENT, radiusDp: Int = 8,
                    action: () -> Unit) = label(s, 14f, Color.WHITE).apply {
        minWidth = dp(48)
        setPadding(dp(8), 0, dp(8), 0)
        setSingleLine()
        minHeight = dp(48)
        if (fill != null) background = controlBackground(fill, dp(radiusDp))
        setOnClickListener { action() }
        // The terminal must remain the only keyboard target on a resize.
        isFocusable = false
    }
    private fun note(text: String) = Toast.makeText(this, text, Toast.LENGTH_SHORT).show()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        (application as NebulaApplication).prepareTools()
        appearance = Appearance.read(this)
        root = object : LinearLayout(this) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val available = MeasureSpec.getSize(heightMeasureSpec) - paddingTop - paddingBottom
                this@MainActivity.top.visibility = if (available < dp(235)) GONE else VISIBLE
                // In a shallow landscape IME window put the tab switcher
                // beside the prompt so both stay reachable during rotation.
                val side = available < dp(176) && MeasureSpec.getSize(widthMeasureSpec) >= dp(480)
                val direction = if (side) HORIZONTAL else VERTICAL
                if (orientation != direction) {
                    orientation = direction
                    strip.layoutParams.width = if (side) dp(176) else LayoutParams.MATCH_PARENT
                    grid.layoutParams.width = if (side) 0 else LayoutParams.MATCH_PARENT
                    grid.layoutParams.height = if (side) LayoutParams.MATCH_PARENT else 0
                }
                strip.visibility = if (side || available >= dp(176)) VISIBLE else GONE
                status.visibility = if (side || available < dp(120)) GONE else VISIBLE
                toolStrip.visibility = if (side || available < dp(98)) GONE else VISIBLE
                super.onMeasure(widthMeasureSpec, heightMeasureSpec)
            }
        }.apply {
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
        top = row()
        root.addView(top)
        tabs = row()
        strip = HorizontalScrollView(this).apply {
            preferSmoothMotion()
            isHorizontalScrollBarEnabled = false
            setPadding(dp(10), 0, dp(10), dp(5))
            addView(tabs)
        }
        root.addView(strip)
        grid = PanelGrid(this, 1, { activate(it) }, { shell, h, w ->
            if (shell.dimensions != (h to w)) {
                shell.send(rows = h, cols = w)
                service?.snapshot()
            }
            if (current === shell) updateStatus()
        }, { layout -> current?.let { activate(it, layout) } }) { view ->
            view.output = { if (view === terminal) send(it) }
            view.shortcut = { view === terminal && handleShortcut(it) }
            view.zoom = ::zoomBy
            view.paste = { if (view === terminal) confirmPaste(it) }
            view.copy = {
                grid.tab(view)?.let { activate(it); selectOutput() }
            }
            view.scroll = { grid.tab(view)?.send(scroll = it) }
        }
        grid.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            if (current == null) grid.post { if (current == null) connect() }
        }
        root.addView(grid, LinearLayout.LayoutParams(-1, 0, 1f).apply {
            setMargins(dp(13), dp(8), dp(13), 0)
        })
        status = label("", 12f).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), 0, dp(8), 0)
            setSingleLine()
            minHeight = dp(28)
            setOnClickListener { statusClicked() }
        }
        root.addView(status, -1, -2)
        tools = row().apply { setPadding(dp(4), 0, dp(4), 0) }
        toolStrip = HorizontalScrollView(this).apply {
            preferSmoothMotion()
            isHorizontalScrollBarEnabled = false
            addView(tools)
        }
        root.addView(toolStrip, -1, -2)
        renderAppearance()
        setContentView(root)
        terminal.requestFocus()
    }

    private fun showAppearance() {
        if (settings != null || isFinishing) return
        settings = AppearanceDialog(this, appearance) { next ->
            appearance = next
            next.save(this)
            renderAppearance()
        }.also {
            it.setOnDismissListener { settings = null }
            it.show()
        }
    }

    private fun renderAppearance() {
        root.setBackgroundColor(ink)
        top.removeAllViews()
        val compact = resources.configuration.screenWidthDp < 530
        top.setPadding(dp(if (compact) 8 else 12), 0, dp(4), 0)
        if (!compact) top.addView(label(">_", 19f, violet))
        top.addView(label(if (compact) "Nebula" else " Nebula", 17f, colors.text).apply {
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            maxLines = 1
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            if (compact) setAutoSizeTextTypeUniformWithConfiguration(
                9, 15, 1, android.util.TypedValue.COMPLEX_UNIT_DIP
            )
        }, LinearLayout.LayoutParams(0, -2, 1f))
        top.addView(key(if (compact) "◫" else "◫  Paneles") { panelMenu() }.apply {
            contentDescription = "Paneles"
            minWidth = dp(if (compact) 38 else 48)
            textSize = if (compact) 19f else 14f
            setTextColor(violet)
        })
        if (resources.configuration.screenWidthDp >= 720) {
            top.addView(key("Proyectos") { projects.list() }.apply { setTextColor(violet) })
        }
        if (resources.configuration.screenWidthDp >= 900) {
            top.addView(key("Archivos") { openFiles() }.apply { setTextColor(violet) })
        }
        top.addView(key("Registro") { showCommands() }.apply {
            setTextColor(mint)
            textSize = 13f
        })
        top.addView(key("⚙") { showAppearance() }.apply {
            contentDescription = "Apariencia"
            textSize = 19f
        })
        top.addView(key("＋") { addShell() }.apply {
            contentDescription = "Nueva pestaña"
            textSize = 18f
        })
        top.addView(key("⋮") { menu() }.apply {
            contentDescription = "Opciones"
            textSize = 21f
        })
        renderTools(false)
        grid.configure(appearance)
        refreshTabs(restyle = true)
        updateStatus()
        applyFullscreen()
    }

    private fun renderTools(functions: Boolean) {
        toolStrip.scrollTo(0, 0)
        if (functions) {
            tools.removeAllViews()
            for (n in 0..12) {
                val button = key(if (n == 0) "ABC" else "F$n", colors.key, 9) {
                    if (n == 0) renderTools(false)
                    else send(TerminalKeys.encode(KeyEvent.KEYCODE_F1 + n - 1))
                }.apply {
                    contentDescription = if (n == 0) "Volver a teclas rápidas" else "Enviar F$n"
                    setTextColor(if (n == 0) mint else colors.text)
                }
                tools.addView(button, LinearLayout.LayoutParams(-2, -2).apply {
                    setMargins(dp(2), dp(4), dp(2), dp(4))
                })
            }
            return
        }
        tools.removeAllViews()
        toolStrip.setBackgroundColor(panel)
        for (k in appearance.keys) {
            val button = key(k.label, colors.key, 9) {
                when (k) {
                    ExtraKey.LEFT -> terminal.arrow("D")
                    ExtraKey.UP -> terminal.arrow("A")
                    ExtraKey.DOWN -> terminal.arrow("B")
                    ExtraKey.RIGHT -> terminal.arrow("C")
                    ExtraKey.PASTE -> confirmPaste(null)
                    ExtraKey.KEYBOARD -> terminal.performClick()
                    ExtraKey.ZOOM_IN -> zoomBy(1)
                    ExtraKey.ZOOM_OUT -> zoomBy(-1)
                    else -> send(k.code)
                }
            }.apply {
                contentDescription = k.description
                setTextColor(when (k) {
                    ExtraKey.BREAK -> mint
                    ExtraKey.PASTE, ExtraKey.ESC -> violet
                    else -> colors.text
                })
            }
            tools.addView(button, LinearLayout.LayoutParams(-2, -2).apply {
                setMargins(dp(2), dp(4), dp(2), dp(4))
            })
        }
    }

    @Suppress("DEPRECATION")
    private fun applyFullscreen() {
        if (!root.isAttachedToWindow) return
        if (Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.apply {
                systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                if (appearance.immersive) hide(WindowInsets.Type.systemBars())
                else show(WindowInsets.Type.systemBars())
            }
        } else {
            window.decorView.systemUiVisibility = if (appearance.immersive)
                View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY else View.SYSTEM_UI_FLAG_VISIBLE
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && ::appearance.isInitialized) applyFullscreen()
    }

    private fun zoomBy(steps: Int) {
        val next = (appearance.size + steps).coerceIn(10, 26)
        if (next == appearance.size) return
        appearance = appearance.copy(size = next)
        appearance.save(this)
        grid.configure(appearance)
    }

    private fun handleShortcut(event: KeyEvent): Boolean {
        val code = event.keyCode
        when {
            code == KeyEvent.KEYCODE_F11 && event.hasNoModifiers() -> if (event.repeatCount == 0) {
                appearance = appearance.copy(immersive = !appearance.immersive)
                appearance.save(this)
                applyFullscreen()
            }
            !event.isCtrlPressed || event.isAltPressed -> return false
            event.isShiftPressed && code == KeyEvent.KEYCODE_G -> if (event.repeatCount == 0) findOutput()
            event.isShiftPressed && code == KeyEvent.KEYCODE_F -> openFiles()
            event.isShiftPressed && code == KeyEvent.KEYCODE_O -> projects.list()
            event.isShiftPressed && code == KeyEvent.KEYCODE_K -> switchTab()
            event.isShiftPressed && code == KeyEvent.KEYCODE_P -> panelMenu()
            event.isShiftPressed && code in KeyEvent.KEYCODE_1..KeyEvent.KEYCODE_4 -> {
                val id = service?.panels?.ids?.getOrNull(code - KeyEvent.KEYCODE_1)
                shells.find { it.id == id }?.let { activate(it) }
            }
            code == KeyEvent.KEYCODE_COMMA -> showAppearance()
            code == KeyEvent.KEYCODE_0 -> zoomBy(14 - appearance.size)
            code == KeyEvent.KEYCODE_MINUS -> zoomBy(-1)
            code == KeyEvent.KEYCODE_EQUALS || code == KeyEvent.KEYCODE_PLUS -> zoomBy(1)
            code == KeyEvent.KEYCODE_T && event.isShiftPressed -> if (event.repeatCount == 0) addShell()
            code == KeyEvent.KEYCODE_TAB -> if (shells.isNotEmpty()) {
                val delta = if (event.isShiftPressed) -1 else 1
                activate(shells[(shells.indexOf(current) + delta + shells.size) % shells.size])
            }
            else -> return false
        }
        return true
    }

    @Deprecated("Activity document picker callback")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode == RESULT_OK) data?.data?.let { projects.document(requestCode, it) }
    }

    override fun onStart() {
        super.onStart()
        val stored = Appearance.read(this)
        if (stored != appearance) {
            appearance = stored
            renderAppearance()
        }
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
        settings?.dismiss()
        settings = null
        browser?.dismiss()
        browser = null
        options?.dismiss()
        outputSearch?.dismiss()
        picker?.dismiss()
        picker = null
        warning?.dismiss()
        warning = null
        projects.dismiss()
        ssh.dismiss()
        service?.onProject = null
        service?.onReady = null
        service?.observer = null
        service = null
        current = null
        tabs.removeAllViews()
        grid.display(Panels(), emptyList(), null)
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
        val previous = owner.selected ?: shells.lastOrNull()
        if (previous == null) addShell() else activate(previous)
    }

    private fun onFrame(tab: Shell?) {
        if (tab == null) {
            finishAndRemoveTask()
            return
        }
        val previous = if (tab === current) terminal.frame else null
        grid.update(tab)
        if (tab === current) {
            val next = tab.frame
            // A new live frame only changes terminal contents. Command
            // callbacks reuse the same frame and must still update status.
            if (previous == null || next == null || previous === next || tab.finished ||
                previous.offset != next.offset || previous.highlighted != next.highlighted) {
                updateStatus()
            }
        } else if (tab.unread) {
            val i = shells.indexOf(tab)
            if (i >= 0) (tabs.getChildAt(i) as? TextView)?.let { showActivity(it, tab) }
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
        if (!owner.canOpen(1)) { note("Límite de $MAX_TABS pestañas. Cierra una para continuar."); return }
        activate(owner.open(terminal.rows, terminal.cols, mode = mode))
    }

    private fun activate(shell: Shell, layout: Panels? = null) {
        val owner = service ?: return
        if (shell !in shells) return
        val panels = layout ?: owner.panels.select(shell.id, owner.selected?.id)
        owner.display(panels, shell)
        current = shell
        // A private pane still needs capture protection when another pane has focus.
        val secure = WindowManager.LayoutParams.FLAG_SECURE
        val protect = shells.any { it.id in panels.ids && it.mode == TabMode.PRIVATE }
        // Window.setFlags dispatches a layout change even if no bit changes.
        if (protect != (window.attributes.flags and secure != 0)) {
            window.setFlags(if (protect) secure else 0, secure)
        }
        grid.display(panels, shells, shell)
        refreshTabs()
        updateStatus()
    }

    private fun switchTab() {
        val owner = service ?: return
        if (shells.isEmpty() || picker != null || warning != null) return
        picker = tabPicker(this, owner, appearance) { target ->
            if (service === owner && target in shells && !isFinishing) activate(target)
        }.also { dialog -> dialog.setOnDismissListener { if (picker === dialog) picker = null } }
    }

    private fun panelMenu() {
        val owner = service ?: return
        val shell = current ?: return
        val layout = owner.panels
        val actions = linkedMapOf<String, () -> Unit>()
        fun arrange(count: Int, across: Boolean) {
            while (shells.size < count) owner.open(terminal.rows, terminal.cols)
            activate(shell, layout.arrange(count, across, shell.id, shells.map { it.id }))
        }
        actions["Proyectos"] = { projects.list() }
        actions["Buscar pestaña"] = { switchTab() }
        actions["Dos columnas"] = { arrange(2, true) }
        actions["Dos filas"] = { arrange(2, false) }
        actions["Cuadrícula 2 × 2"] = { arrange(4, true) }
        if (layout.ids.size > 1) {
            actions["Solo esta pestaña"] = { arrange(1, true) }
            actions["Ocultar panel"] = {
                val next = layout.remove(shell.id)
                activate(shells.first { it.id == next.ids.first() }, next)
            }
            actions["Centrar divisores"] = { activate(shell, layout.copy(x = 50, y = 50)) }
        }
        actions["Renombrar pestaña"] = { rename(shell) }
        if (layout.ids.size < 4) {
            for (other in shells.filter { it.id !in layout.ids }) {
                actions["Añadir · ${other.label}  #${other.id}"] = {
                    activate(other, layout.copy(ids = layout.ids + other.id))
                }
            }
        }
        AlertDialog.Builder(this).setTitle("Paneles · ${shell.label}")
            .setItems(actions.keys.toTypedArray()) { _, index ->
                if (service === owner && shell === current) actions.values.elementAt(index)()
            }.setNegativeButton("Cancelar", null).show()
    }

    private fun findOutput() {
        val shell = current ?: return
        if (!shell.searchable) return note("Disponible en pestañas locales activas y no privadas")
        val edit = EditText(this).apply {
            setSingleLine()
            hint = "Texto exacto en la salida"
            isSaveEnabled = false
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING or
                android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH
            setText(shell.query)
            selectAll()
        }
        val dialog = AlertDialog.Builder(this).setTitle("Buscar en salida")
            .setView(FrameLayout(this).apply { setPadding(dp(24), dp(8), dp(24), dp(4)); addView(edit) })
            .setNegativeButton("Cancelar", null).setNeutralButton("Siguiente", null)
            .setPositiveButton("Anterior", null).create()
        dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        outputSearch = dialog
        dialog.setOnDismissListener { if (outputSearch === dialog) outputSearch = null }
        fun find(older: Boolean) {
            val text = edit.text.toString()
            if (text.isEmpty() || text.toByteArray().size > 256 || text.any { it.isISOControl() }) {
                edit.error = "Usa de 1 a 256 bytes de texto en una sola línea"
                return
            }
            dialog.dismiss()
            if (current !== shell || !shell.find(text, older) {
                    if (!isDestroyed && current === shell) note("Sin coincidencias en la salida disponible")
                }) note("Búsqueda no disponible")
        }
        dialog.show()
        edit.requestFocus()
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { find(true) }
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { find(false) }
        edit.setOnEditorActionListener { _, action, event ->
            if (action == android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH ||
                event?.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN) {
                find(true)
                true
            } else false
        }
    }

    private fun rename(shell: Shell) {
        val edit = EditText(this).apply {
            setSingleLine()
            hint = "Nombre opcional"
            setText(shell.title)
            selectAll()
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        }
        val dialog = AlertDialog.Builder(this).setTitle("Renombrar pestaña")
            .setView(FrameLayout(this).apply { setPadding(dp(24), dp(8), dp(24), dp(4)); addView(edit) })
            .setNegativeButton("Cancelar", null).setPositiveButton("Guardar", null).create()
        if (shell.mode == TabMode.PRIVATE) dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dialog.show()
        edit.requestFocus()
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val name = edit.text.toString().trim()
            when {
                !Panels.validName(name) -> edit.error = "Hasta 24 letras, números, espacios, puntos, guiones o guiones bajos"
                name.isNotEmpty() && shells.any { it !== shell && (it.title.equals(name, true) || it.label.equals(name, true)) } ->
                    edit.error = "Nombre en uso"
                else -> {
                    if (shell in shells) {
                        shell.title = name
                        service?.snapshot()
                        refreshTabs()
                        grid.update(shell)
                    }
                    dialog.dismiss()
                }
            }
        }
    }

    private fun showActivity(tab: TextView, shell: Shell) {
        val unread = shell.unread && !shell.finished
        if (unread == (tab.compoundDrawables[2] != null)) return
        val dot = if (unread) android.graphics.drawable.GradientDrawable().apply {
            shape = android.graphics.drawable.GradientDrawable.OVAL
            setColor(mint)
            setBounds(0, 0, dp(7), dp(7))
        } else null
        tab.compoundDrawablePadding = dp(6)
        tab.setCompoundDrawables(null, null, dot, null)
        tab.contentDescription = if (unread) "${shell.label}, actividad nueva" else null
    }

    private fun refreshTabs(restyle: Boolean = false) {
        // Reuse the measured controls for a selection change. Replacing
        // them leaves zero-sized tap targets until the next layout pass.
        // Shells append in order. Drop only closed controls, preserving
        // the existing layout and touch targets when another tab opens.
        var indexInStrip = 0
        while (indexInStrip < tabs.childCount) {
            if (tabs.getChildAt(indexInStrip).tag === shells.getOrNull(indexInStrip)) indexInStrip++
            else tabs.removeViewAt(indexInStrip)
        }
        for ((index, shell) in shells.withIndex()) {
            val selected = current === shell
            val existing = tabs.getChildAt(index) as? TextView
            val tab = existing ?: key("", fill = null) { activate(shell) }.apply {
                tag = shell
                setPadding(dp(17), 0, dp(17), 0)
                minHeight = dp(48)
                // A TextView normally posts performClick after ACTION_UP.
                // Hardware keys queued immediately after a tap must already
                // target this PTY. The scroll parent sends CANCEL on a drag.
                setOnTouchListener { view, event ->
                    when (event.actionMasked) {
                        MotionEvent.ACTION_DOWN -> view.isPressed = true
                        MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_POINTER_DOWN -> view.isPressed = false
                        MotionEvent.ACTION_MOVE -> if (event.x < 0 || event.x >= view.width ||
                            event.y < 0 || event.y >= view.height) view.isPressed = false
                        MotionEvent.ACTION_UP -> {
                            val click = view.isPressed && event.x >= 0 && event.x < view.width &&
                                event.y >= 0 && event.y < view.height
                            view.isPressed = false
                            if (click) view.performClick()
                        }
                    }
                    true
                }
                tabs.addView(this)
            }
            val label = shell.label
            if (tab.text != label) tab.text = label
            showActivity(tab, shell)
            if (existing == null || restyle) {
                val states = arrayOf(intArrayOf(android.R.attr.state_selected), intArrayOf())
                tab.setTextColor(ColorStateList(states, intArrayOf(violet, muted)))
                val fill = ColorStateList(states, intArrayOf(colors.active, Color.TRANSPARENT))
                tab.background = keycap(fill, (application as NebulaApplication).keyRadius(dp(10)))
            }
            if (tab.isSelected != selected) tab.isSelected = selected
            if (selected) tab.post {
                if (tab.isSelected) tab.requestRectangleOnScreen(android.graphics.Rect(0, 0, tab.width, tab.height))
            }
        }
    }

    private fun updateStatus() {
        val tab = current ?: return
        val frame = tab.frame
        val result = tab.last
        status.setTextColor(when {
            tab.error != null || (result?.code ?: 0) > 0 -> colors.danger
            result?.code == 0 -> mint
            else -> muted
        })
        status.accessibilityLiveRegion = if (tab.mode == TabMode.PRIVATE)
            View.ACCESSIBILITY_LIVE_REGION_NONE else View.ACCESSIBILITY_LIVE_REGION_POLITE
        val message = tab.error ?: when {
            tab.remote != null && frame == null -> "Conectando por SSH…"
            tab.remote != null && frame != null && frame.exit >= 0 -> "SSH desconectado · vuelve a conectar desde el perfil"
            frame == null -> "Iniciando /system/bin/sh…"
            frame.exit >= 0 && result != null && result.signal > 0 -> "Salida ${frame.exit} · Señal ${result.signal}"
            frame.exit >= 0 -> "Salida ${frame.exit}  ·  Pulsa ＋ para otra shell"
            frame.highlighted -> "Coincidencia  ↑ ${frame.offset}   ·   Toca aquí para volver"
            frame.offset > 0 -> "Historial  ↑ ${frame.offset}   ·   Toca aquí para volver"
            tab.remote != null -> "SSH · ${tab.remote.address} · privada"
            result != null -> result.detail
            tab.mode == TabMode.PRIVATE -> "Privada · sin registro ni recuperación"
            tab.mode == TabMode.RECORDED -> "Historial activo · se guardan los comandos"
            else -> "sh   ·   ${terminal.cols}×${terminal.rows}   ·   ${Build.SUPPORTED_ABIS.first()}   ·   UTF-8"
        }
        val text = if (service?.layoutAvailable == false) "Temporal · $message" else message
        if (status.text.toString() != text) status.text = text
    }

    private fun statusClicked() {
        val tab = current ?: return
        val frame = tab.frame
        val result = tab.last
        if (frame != null && (frame.offset > 0 || frame.highlighted)) tab.send(scroll = -100000)
        else if (result != null && tab.mode != TabMode.PRIVATE) {
            AlertDialog.Builder(this).setTitle(result.detail)
                .setMessage(result.directory.ifEmpty { "Carpeta desconocida" })
                .setPositiveButton("Cerrar", null).show()
        }
    }

    private fun send(text: String) {
        val target = current
        if (target == null || target.finished) note("La sesión terminó")
        else if (!target.send(text)) note("Entrada rechazada. Espera a que el programa lea o reduce el texto.")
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
            .setView(ScrollView(this).apply { preferSmoothMotion(); addView(text) }).setPositiveButton("Cerrar", null).show()
    }

    private fun openFiles() {
        val tab = current ?: return
        if (tab.mode == TabMode.PRIVATE) {
            note("Abre Archivos desde una pestaña normal")
            return
        }
        val home = filesDir.canonicalPath
        val folder = tab.directory.takeIf { it.startsWith("$home/") }
            ?.removePrefix("$home/").orEmpty()
        startActivity(Intent(this, FilesActivity::class.java).putExtra("folder", folder))
    }

    private fun menu() {
        // A popup anchored above a visible IME can put session controls
        // behind it on small phones. Give the list its own scrollable window.
        val actions = linkedMapOf<String, () -> Unit>()
        if (resources.configuration.screenWidthDp < 900) actions["Archivos"] = { openFiles() }
        actions["SSH y SFTP"] = { ssh.list() }
        if (current?.searchable == true) actions["Buscar en salida"] = { findOutput() }
        actions["Teclas de función"] = { renderTools(true) }
        actions["Pegar"] = { confirmPaste(null) }
        actions["Seleccionar salida"] = { selectOutput() }
        actions["Desconectar"] = { finishAndRemoveTask() }
        actions["Diagnóstico PTY"] = { startActivity(Intent(this, DiagnosticActivity::class.java)) }
        current?.let { tab ->
            actions["Cerrar pestaña"] = {
                AlertDialog.Builder(this).setTitle(if (tab.remote != null) "Cerrar SSH" else "Cerrar sh ${tab.id}")
                    .setMessage(if (tab.remote != null) "Se cerrará la conexión. El servidor decide qué tareas continúan." else "La shell y sus tareas en primer plano se detendrán.")
                    .setNegativeButton("Cancelar", null)
                    .setPositiveButton("Cerrar") { _, _ ->
                        service?.close(tab)
                        if (shells.isEmpty()) finish() else activate(service?.selected ?: shells.last())
                    }.show()
            }
        }
        actions["Detener sesiones"] = {
            AlertDialog.Builder(this).setTitle("Detener sesiones")
                .setMessage("Se cerrarán todas las shells y sus tareas en primer plano.")
                .setNegativeButton("Cancelar", null)
                .setPositiveButton("Detener") { _, _ -> service?.stopSessions() }.show()
        }
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            actions["Permitir notificaciones"] = {
                requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 1)
            }
        }
        val dialog = AlertDialog.Builder(this).setItems(actions.keys.toTypedArray()) { _, index ->
            actions.values.elementAt(index)()
        }.create()
        options = dialog
        dialog.setOnDismissListener { if (options === dialog) options = null }
        dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN)
        dialog.show()
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        // A transient zero-height layout while rotating with the IME up can
        // move focus to a toolbar. Never let Space/Enter operate a tab button.
        if (::grid.isInitialized && !terminal.hasFocus() &&
            (event.isPrintingKey || TerminalKeys.supports(event.keyCode) || event.keyCode == KeyEvent.KEYCODE_ENTER ||
             event.keyCode == KeyEvent.KEYCODE_SPACE || event.keyCode == KeyEvent.KEYCODE_DEL)) {
            terminal.requestFocus()
            if (event.action == KeyEvent.ACTION_UP || terminal.dispatchKeyEvent(event)) return true
        }
        return super.dispatchKeyEvent(event)
    }
}
