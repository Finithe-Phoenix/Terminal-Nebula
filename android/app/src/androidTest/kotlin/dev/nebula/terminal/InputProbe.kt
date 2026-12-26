package dev.nebula.terminal

import android.app.Activity
import android.app.NotificationManager
import android.app.Instrumentation
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.view.*
import android.view.inputmethod.EditorInfo
import android.view.inspector.WindowInspector
import android.widget.TextView
import java.io.File

/** Runs only in the test APK. Exercise real IME callbacks without a debug command receiver. */
class InputProbe : Instrumentation() {
    private var upgrade: String? = null
    private var capacity: String? = null
    private var performance = false
    private var files = false
    private var projects = false
    private var projectSamples = 0
    private var longestPromptMs = 0L
    private var talkBack = false
    override fun onCreate(arguments: Bundle?) {
        upgrade = arguments?.getString("upgrade")
        capacity = arguments?.getString("capacity")
        performance = arguments?.getString("performance") == "true"
        files = arguments?.getString("files") == "true"
        projects = arguments?.getString("projects") == "true"
        talkBack = arguments?.getString("talkback") == "true"
        super.onCreate(arguments)
        start()
    }

    private fun until(label: String, predicate: () -> Boolean) {
        val limit = SystemClock.elapsedRealtime() + 10000
        while (SystemClock.elapsedRealtime() < limit) {
            if (predicate()) return
            SystemClock.sleep(50)
        }
        error("Timeout: $label")
    }

    private fun button(id: Int) {
        until("dialog button $id") {
            var clicked = false
            runOnMainSync {
                val target = WindowInspector.getGlobalWindowViews()
                    .mapNotNull { it.findViewById<View>(id) }.firstOrNull { it.isShown }
                clicked = target?.performClick() == true
            }
            clicked
        }
        waitForIdleSync()
    }

    private fun findText(view: View, prefix: String): TextView? {
        if (view is TextView && view.text.toString().startsWith(prefix)) return view
        if (view is ViewGroup) {
            for (i in 0 until view.childCount) {
                findText(view.getChildAt(i), prefix)?.let { return it }
            }
        }
        return null
    }

    // Only touch new, randomly named test databases. Damage the SQLite
    // signature after a clean close, then check each failed operation.
    private fun damagedStorage() {
        val row = SavedTab(3, true, "demo", 25, 80, null)
        val result = CommandResult(42, 11, 17, 0, "demo", "echo test")
        for (layout in listOf(true, false)) {
            val name = "damaged-" + java.util.UUID.randomUUID() + ".db"
            val file = targetContext.getDatabasePath(name)
            check(!file.exists())
            fun write() {
                if (layout) TabStore(targetContext, name).use { it.save(listOf(row)) }
                else CommandLog(targetContext, name).use { it.append(TabMode.RECORDED, result) }
            }
            fun read() {
                if (layout) TabStore(targetContext, name).use { check(it.read() == listOf(row)) }
                else CommandLog(targetContext, name).use { check(it.entries().single().result == result) }
            }
            try {
                write()
                read()
                val clean = file.readBytes()
                check(clean.size >= 512 && clean[0] == 'S'.code.toByte())
                val damaged = clean.clone().also { it[0] = 0 }
                file.writeBytes(damaged)
                for (operation in listOf(::read, ::write)) {
                    val failure = runCatching { operation() }.exceptionOrNull()
                    check(failure is android.database.sqlite.SQLiteException)
                    check(file.isFile && file.readBytes().contentEquals(damaged))
                }
                // Only this fixture has a known-good image.
                file.writeBytes(clean)
                read()
            } finally {
                targetContext.deleteDatabase(name)
            }
        }
    }

    private fun checkStorage() {
        val old = "legacy-layout.db"
        targetContext.deleteDatabase(old)
        try {
            targetContext.openOrCreateDatabase(old, 0, null).use { db ->
                db.execSQL("CREATE TABLE tabs(position INTEGER PRIMARY KEY,number INTEGER,selected INTEGER,folder TEXT,rows INTEGER,cols INTEGER,result INTEGER)")
                db.execSQL("INSERT INTO tabs VALUES(0,1,1,'demo',20,50,NULL)")
                db.version = 1
            }
            TabStore(targetContext, old).use { db ->
                val tab = SavedTab(1,true,"demo",20,50,null)
                check(db.read() == listOf(tab))
                val custom = tab.copy(title = "Cliente", slot = 0, across = false, splitX = 37, splitY = 62)
                db.save(listOf(custom))
                check(db.read().single() == custom)
            }
        } finally {
            targetContext.deleteDatabase(old)
        }
        val prior = "layout-v2-test.db"
        targetContext.deleteDatabase(prior)
        try {
            targetContext.openOrCreateDatabase(prior, 0, null).use { db ->
                db.execSQL("""CREATE TABLE tabs(position INTEGER PRIMARY KEY CHECK(position BETWEEN 0 AND 5),
                    number INTEGER UNIQUE,selected INTEGER,folder TEXT,rows INTEGER,cols INTEGER,result INTEGER,
                    title TEXT,slot INTEGER,across INTEGER,split_x INTEGER,split_y INTEGER)""")
                db.execSQL("INSERT INTO tabs VALUES(5,19,1,'demo',25,85,NULL,'API',0,0,38,58)")
                db.execSQL("INSERT INTO tabs VALUES(0,2,0,NULL,24,80,17,'',-1,1,50,50)")
                db.version = 2
            }
            val base = listOf(SavedTab(2,false,null,24,80,17),
                SavedTab(19,true,"demo",25,85,null,"API",0,false,38,58))
            val full = base + List(MAX_TABS - 2) { base.first().copy(id = 30 + it) }
            TabStore(targetContext, prior).use { db ->
                check(db.read() == base)
                check(db.readableDatabase.version == 3)
                db.save(full)
                check(runCatching { db.save(full + base.first().copy(id = 90)) }
                    .exceptionOrNull() is IllegalArgumentException)
                check(runCatching {
                    db.writableDatabase.execSQL("UPDATE tabs SET position=20 WHERE position=19")
                }.exceptionOrNull() is android.database.sqlite.SQLiteConstraintException)
            }
            TabStore(targetContext, prior).use { db -> check(db.read() == full) }
        } finally {
            targetContext.deleteDatabase(prior)
        }
        val name = "probe.db"
        val rows = listOf(SavedTab(2, true, "demo", 20, 50, null),
            SavedTab(5, false, null, 24, 80, 17))
        try {
            TabStore(targetContext, name).use { db ->
                db.save(rows)
                val failure = runCatching { db.save(rows + rows.first()) }.exceptionOrNull()
                check(failure is android.database.sqlite.SQLiteConstraintException)
                check(db.read() == rows)
            }
            TabStore(targetContext, name).use { check(it.read() == rows) }
            val home = targetContext.filesDir.canonicalFile
            check(rows.first().copy(folder = "..").resolve(home) == null)
            check(rows.first().copy(folder = "/system").resolve(home) == null)
            check(rows.first().copy(folder = "").resolve(home) == home)
        } finally {
            targetContext.deleteDatabase(name)
        }
    }

    private fun visible(prefix: String): TextView? = WindowInspector.getGlobalWindowViews()
        .asReversed().mapNotNull { findText(it, prefix) }.firstOrNull { it.isShown }

    private fun ui(label: String, check: () -> Boolean) {
        until(label) {
            var ok = false
            runOnMainSync { ok = check() }
            ok
        }
    }

    private fun click(prefix: String) {
        ui("click $prefix") { visible(prefix)?.performClick() == true }
        waitForIdleSync()
    }

    private fun checkAppearance(app: Activity, commit: (String) -> Unit) {
        for (p in Palette.entries) {
            for (foreground in listOf(p.accent, p.text, p.muted, p.good, p.danger)) {
                for (background in listOf(p.background, p.panel, p.key, p.active)) {
                    val ratio = (android.graphics.Color.luminance(foreground) + .05) /
                        (android.graphics.Color.luminance(background) + .05)
                    check(ratio >= 4.5) { "$p contrast $ratio" }
                }
            }
        }
        fun view() = app.currentFocus as TerminalView
        fun read() = Appearance.read(targetContext)
        fun shortcut(code: Int, meta: Int = KeyEvent.META_CTRL_ON) {
            val event = KeyEvent(0, 0, KeyEvent.ACTION_DOWN, code, 0, meta)
            check(view().dispatchKeyEvent(event))
        }
        runOnMainSync {
            val terminal = view()
            val info = terminal.createAccessibilityNodeInfo()
            check(info.isScrollable && info.contentDescription.contains("nebula $"))
            val plus = info.actionList.single { it.label == "Ampliar texto" }
            check(terminal.performAccessibilityAction(plus.id, null))
            check(read().size == 15)
            shortcut(KeyEvent.KEYCODE_MINUS)
            check(read().size == 14)
            val coords = MotionEvent.PointerCoords().apply {
                setAxisValue(MotionEvent.AXIS_VSCROLL, 1f)
            }
            val wheel = MotionEvent.obtain(0, 0, MotionEvent.ACTION_SCROLL, 1,
                arrayOf(MotionEvent.PointerProperties().apply { id = 0; toolType = MotionEvent.TOOL_TYPE_MOUSE }),
                arrayOf(coords), KeyEvent.META_CTRL_ON, 0, 1f, 1f, 0, 0, InputDevice.SOURCE_MOUSE, 0)
            check(terminal.onGenericMotionEvent(wheel))
            wheel.recycle()
            check(read().size == 15)
            shortcut(KeyEvent.KEYCODE_0)
            shortcut(KeyEvent.KEYCODE_F11, 0)
            check(read().immersive)
            shortcut(KeyEvent.KEYCODE_F11, 0)
            shortcut(KeyEvent.KEYCODE_COMMA)
        }
        click("Azul")
        click("Cancelar")
        check(read() == Appearance())
        click("⚙")
        click("AMOLED")
        click("Noto Sans Mono")
        click("^Z")
        click("Guardar")
        val saved = read()
        check(saved.noto && saved.palette == Palette.AMOLED && saved.keys.last() == ExtraKey.STOP)
        ui("IME target ready") { app.hasWindowFocus() && app.currentFocus is TerminalView }
        // A closing dialog can finish an old hide animation after its
        // window loses focus. Wait for a stable keyboard, not the first frame.
        val ime = WindowInsets.Type.ime()
        var since = 0L
        var requested = 0L
        ui("keyboard visible") {
            val now = SystemClock.uptimeMillis()
            val v = view()
            if (!v.rootWindowInsets.isVisible(ime) || v.rootWindowInsets.getInsets(ime).bottom == 0) {
                since = 0L
                if (now - requested > 750) {
                    v.performClick()
                    requested = now
                }
            } else if (since == 0L) since = now
            since > 0 && now - since >= 600
        }
        runOnMainSync { shortcut(KeyEvent.KEYCODE_EQUALS) }
        commit("seq 1 60; echo displayOK")
        commit("\n")
        ui("cursor above IME after scroll and zoom") {
            val v = view()
            val insets = v.rootWindowInsets
            val pos = IntArray(2)
            v.getLocationInWindow(pos)
            val bottom = app.window.decorView.height - insets.getInsets(ime).bottom
            insets.isVisible(ime) && v.contentDescription.contains("displayOK") &&
                v.contentDescription.trimEnd().endsWith("nebula $") && v.cursorBottom <= v.height &&
                pos[1] + v.height <= bottom && v.hasFocus()
        }
        runOnMainSync { app.window.insetsController?.hide(ime) }
        ui("keyboard closed") { !view().rootWindowInsets.isVisible(ime) }
        click("⚙")
        click("Restablecer ajustes")
        click("Guardar")
        check(read() == Appearance())
        ui("terminal focus restored") { app.hasWindowFocus() && app.currentFocus is TerminalView }
    }

    private fun checkCommands(app: Activity, commit: (String) -> Unit) {
        fun entries() = CommandLog(targetContext).use { it.entries() }
        fun line(text: String) { commit(text); commit("\n") }
        fun expect(text: String, status: Int) {
            until("command $text, code $status") {
                entries().any { it.result.command == text && it.result.code == status &&
                    it.result.elapsed >= 0 && it.result.started > 0 && it.result.directory.isNotEmpty() }
            }
        }
        CommandLog(targetContext).use { it.remove(null) }
        ui("normal tab") { app.currentFocus?.contentDescription?.contains("nebula $") == true }
        line("echo hiddenNormal")
        ui("normal success") { visible("Código 0 ·") != null }
        check(entries().isEmpty())
        // Multiple submits in one paste, verify the final result even without logging.
        commit("true\nfalse\n")
        button(android.R.id.button1)
        ui("last code of rapid pair") { visible("Código 1 ·") != null }
        click("Registro")
        click("+ Con historial")
        button(android.R.id.button1)
        ui("recorded prompt") {
            visible("Hist  ") != null && app.currentFocus?.contentDescription?.contains("nebula $") == true
        }
        line("echo ok | tr a-z A-Z")
        expect("echo ok | tr a-z A-Z", 0)
        line("sh -c 'exit 17'")
        expect("sh -c 'exit 17'", 17)
        line("echo 'first")
        line("last'")
        expect("echo 'first\nlast'", 0)
        line("sleep 30")
        ui("running") { visible("En curso") != null }
        SystemClock.sleep(400)
        click("^C")
        expect("sleep 30", 130)
        check(entries().first().result.signal == -1)
        click("Registro")
        click("Errores")
        ui("only failures") { visible("sleep 30") != null && visible("echo ok |") == null }
        click("☆")
        until("pin favorite") { entries().first().favorite }
        click("Favoritos")
        ui("only favorite") { visible("sleep 30") != null && visible("sh -c") == null }
        click("Todos")
        val edit = android.widget.EditText::class.java
        fun field(v: View): android.widget.EditText? {
            if (edit.isInstance(v)) return edit.cast(v)
            if (v is ViewGroup) {
                for (i in 0 until v.childCount) field(v.getChildAt(i))?.let { return it }
            }
            return null
        }
        runOnMainSync {
            val search = WindowInspector.getGlobalWindowViews().mapNotNull(::field).first { it.isShown }
            search.setText("EXIT 17")
        }
        ui("filtered") { visible("sh -c 'exit 17'") != null && visible("sleep 30") == null }
        click("Cerrar")
        line("kill -9 $$")
        ui("confirmed signal") { visible("Salida 137 · Señal 9") != null }
        val before = entries()
        click("Registro")
        click("+ Privada")
        ui("private tab") {
            visible("Priv  ") != null && visible("Privada ·") != null &&
                app.window.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0
        }
        line("mkdir -p privateTest && cd privateTest")
        ui("private success") { visible("Código 0 ·") != null }
        line("echo privateMarker; false")
        ui("private failure") { visible("Código 1 ·") != null }
        check(entries() == before)
        check(entries().none { it.result.command.contains("hiddenNormal") })
        TabStore(targetContext).use { db ->
            check(db.read().none { it.id == 4 || it.folder == "privateTest" })
        }
        runOnMainSync {
            val info = checkNotNull(app.currentFocus).createAccessibilityNodeInfo()
            check(info.contentDescription == "Terminal privada")
            check(android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction.ACTION_LONG_CLICK !in info.actionList)
        }
        click("Registro")
        click("Borrar")
        button(android.R.id.button1)
        until("history and favorites cleared") { entries().isEmpty() }
        click("Cerrar")
    }

    private fun checkImmediateSwitch(app: Activity) {
        fun tap(title: String) {
            val v = checkNotNull(findText(app.window.decorView, title))
            val now = SystemClock.uptimeMillis()
            for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
                val e = MotionEvent.obtain(now, now, action, 5f, 5f, 0)
                check(v.dispatchTouchEvent(e))
                e.recycle()
            }
        }
        ui("tab strip laid out") {
            listOf("sh  2", "Priv  4").all { (findText(app.window.decorView, it)?.width ?: 0) > 5 }
        }
        // One dispatch turn, without idle waits between touch and hardware
        // events. Tab 2 is normal, tab 4 private, tab 3 already exited.
        runOnMainSync {
            val target = app.currentFocus as TerminalView
            check((target.parent.parent as PanelGrid).allocated == 1)
            val stale = target.onCreateInputConnection(EditorInfo())
            repeat(5) {
                tap("sh  2")
                check(!stale.commitText("wrong", 1))
                check(!target.privateTab && target.hasFocus())
                check(app.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE == 0)
                check(target.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_X)))
                tap("Priv  4")
                check(target.privateTab && target.hasFocus())
                check(app.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
                check(target.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_Y)))
            }
            check(target.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_ENTER)))
            tap("sh  2")
            check(target.dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_ENTER)))
        }
        ui("all five physical keys reached normal tab") {
            app.currentFocus?.contentDescription?.contains("nebula $ xxxxx") == true
        }
        runOnMainSync { tap("Priv  4") }
        ui("all five physical keys reached private tab") {
            val v = app.currentFocus as TerminalView
            v.frame?.visible?.contains("nebula $ yyyyy") == true && v.contentDescription == "Terminal privada"
        }
    }

    private fun checkPanelPrivacy(app: Activity) {
        click("◫")
        ui("add normal tab to private panel") {
            val row = visible("Añadir · sh  2") ?: return@ui false
            val list = row.parent as? android.widget.ListView ?: return@ui false
            val i = list.getPositionForView(row)
            list.performItemClick(row, i, list.getItemIdAtPosition(i))
        }
        ui("capture protected even when normal pane focused") {
            val v = app.currentFocus as? TerminalView ?: return@ui false
            app.hasWindowFocus() && !v.privateTab && v.contentDescription.contains("xxxxx") &&
                (app.window.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0)
        }
        fun physical(index: Int) {
            val code = KeyEvent.KEYCODE_1 + index
            val down = KeyEvent(0, 0, KeyEvent.ACTION_DOWN, code, 0, KeyEvent.META_CTRL_ON or KeyEvent.META_SHIFT_ON)
            check(app.dispatchKeyEvent(down))
        }
        runOnMainSync {
            val normal = app.currentFocus as TerminalView
            val old = normal.onCreateInputConnection(EditorInfo())
            physical(0)
            val privateView = app.currentFocus as TerminalView
            check((privateView.parent.parent as PanelGrid).allocated == 2)
            check(privateView !== normal && privateView.privateTab && !old.commitText("misdirected", 1))
            val oldPrivate = privateView.onCreateInputConnection(EditorInfo())
            fun rejected(connection: android.view.inputmethod.InputConnection) {
                check(!connection.commitText("late", 1))
                check(!connection.deleteSurroundingText(1, 0))
                check(!connection.performEditorAction(EditorInfo.IME_ACTION_DONE))
                check(!connection.sendKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_Z)))
                check(!connection.performContextMenuAction(android.R.id.paste))
            }
            repeat(5) {
                physical(1)
                check(app.currentFocus === normal)
                rejected(old)
                physical(0)
                check(app.currentFocus === privateView)
                rejected(oldPrivate)
            }
            physical(1)
            check(app.currentFocus === normal)
            val closed = normal.onCreateInputConnection(EditorInfo())
            closed.closeConnection()
            rejected(closed)
            val fresh = normal.onCreateInputConnection(EditorInfo())
            check(fresh.commitText("echo $((9000+701))", 1))
            check(fresh.commitText("\n", 1))
        }
        ui("new IME connection reaches only the normal pane") {
            val view = app.currentFocus as? TerminalView ?: return@ui false
            !view.privateTab && view.contentDescription.contains("9701") &&
                view.contentDescription.trimEnd().endsWith("nebula $") &&
                app.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0
        }
        TabStore(targetContext).use { db -> check(db.read().none { it.id == 4 }) }
    }

    private var panelReport = ""
    private var keyReport = ""

    private fun checkFunctionKeys(app: Activity, commit: (String) -> Unit, report: File) {
        val shortcuts = listOf("OP", "OQ", "OR", "OS", "[15~", "[17~", "[18~", "[19~", "[20~", "[21~", "[23~", "[24~")
        val before = Appearance.read(app)
        runOnMainSync {
            val view = TerminalView(app)
            val out = StringBuilder()
            view.output = { out.append(it) }
            fun key(code: Int, meta: Int = 0) {
                check(view.dispatchKeyEvent(KeyEvent(0, 0, KeyEvent.ACTION_DOWN, code, 0, meta)))
            }
            for (n in shortcuts.indices) key(KeyEvent.KEYCODE_F1 + n)
            check(out.toString() == shortcuts.joinToString("") { "\u001b$it" })
            out.clear()
            key(KeyEvent.KEYCODE_F4, KeyEvent.META_ALT_ON or KeyEvent.META_SHIFT_ON)
            key(KeyEvent.KEYCODE_F11, KeyEvent.META_CTRL_ON)
            key(KeyEvent.KEYCODE_PAGE_DOWN, KeyEvent.META_CTRL_ON or KeyEvent.META_SHIFT_ON)
            key(KeyEvent.KEYCODE_MOVE_END)
            check(out.toString() == "\u001b[1;4S\u001b[23;5~\u001b[6;6~\u001b[F")
            check(TerminalKeys.encode(KeyEvent.KEYCODE_MOVE_HOME, application = true) == "\u001bOH")
        }
        fun prompt(text: String) = ui("keys $text") {
            app.hasWindowFocus() && app.currentFocus?.contentDescription?.contains(text) == true
        }
        fun press(text: String, code: Int, meta: Int = 0) {
            prompt(text)
            runOnMainSync {
                val view = app.currentFocus as TerminalView
                val now = SystemClock.uptimeMillis()
                val event = KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0, meta,
                    KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD)
                check(view.dispatchKeyEventPreIme(event))
                check(view.dispatchKeyEventPreIme(KeyEvent.changeAction(event, KeyEvent.ACTION_UP)))
            }
        }
        commit("neb doctor --keys 1 " + report.name)
        commit("\n")
        press("Pulsa 1", KeyEvent.KEYCODE_1)
        press("Pulsa F1", KeyEvent.KEYCODE_F1)
        press("Mayús+F5", KeyEvent.KEYCODE_F5, KeyEvent.META_SHIFT_ON)
        press("Ctrl+Inicio", KeyEvent.KEYCODE_MOVE_HOME, KeyEvent.META_CTRL_ON)
        press("Pulsa Insert", KeyEvent.KEYCODE_INSERT)
        press("Alt+Supr", KeyEvent.KEYCODE_FORWARD_DEL, KeyEvent.META_ALT_ON)
        press("Ctrl+Espacio", KeyEvent.KEYCODE_SPACE, KeyEvent.META_CTRL_ON)
        press("Pulsa F12", KeyEvent.KEYCODE_F12)
        prompt("Toca F11")
        click("⋮")
        ui("function keys row") {
            val row = visible("Teclas de función") ?: return@ui false
            val list = row.parent as? android.widget.ListView ?: return@ui false
            val i = list.getPositionForView(row)
            list.performItemClick(row, i, list.getItemIdAtPosition(i))
        }
        click("F11")
        click("ABC")
        prompt("Teclas OK")
        ui("shell ready after keys") { app.currentFocus?.contentDescription?.trimEnd()?.endsWith("nebula $") == true }
        check(Appearance.read(app) == before)
        check(report.length() in 1..1024)
        keyReport = report.readText()
    }

    private var inputReport = ""

    private fun checkInput(app: Activity, commit: (String) -> Unit, report: File) {
        val keys = HardwareText()
        val dead = KeyCharacterMap.COMBINING_ACCENT or 0x00b4
        check(keys.compose(dead, false) == "")
        check(keys.compose('e'.code, false) == "é")
        check(keys.compose(dead, false) == "")
        keys.reset()
        check(keys.compose('e'.code, false) == "e")
        check(keys.compose('@'.code, true, true, '2'.code) == "@")
        check(keys.compose('b'.code, true, true, 'b'.code) == "\u001bb")
        check(keys.compose('b'.code, true) == "\u001bb")
        runOnMainSync {
            val view = TerminalView(app)
            val out = StringBuilder()
            view.output = { out.append(it) }
            for (k in listOf(KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT)) {
                check(view.dispatchKeyEvent(KeyEvent(0, 0, KeyEvent.ACTION_DOWN, k, 0, KeyEvent.META_CTRL_ON)))
            }
            check(out.toString() == "\u001b[1;5D\u001b[1;5C")
        }
        fun prompt(text: String) = ui("doctor $text") {
            app.hasWindowFocus() && app.currentFocus?.contentDescription?.contains(text) == true
        }
        fun key(code: Int, meta: Int = 0) {
            runOnMainSync {
                val view = app.currentFocus as TerminalView
                check(view.dispatchKeyEvent(KeyEvent(0, 0, KeyEvent.ACTION_DOWN, code, 0, meta)))
            }
        }
        commit("neb doctor --input 1 " + report.name)
        commit("\n")
        prompt("café1 + Intro")
        commit("café1")
        key(KeyEvent.KEYCODE_ENTER)
        prompt("Pulsa Tab")
        key(KeyEvent.KEYCODE_TAB)
        prompt("Flecha izquierda")
        key(KeyEvent.KEYCODE_DPAD_LEFT)
        prompt("Pulsa Ctrl+A")
        key(KeyEvent.KEYCODE_A, KeyEvent.META_CTRL_ON)
        prompt("#1 y #2 sin Intro")
        commit("#1\n#2")
        button(android.R.id.button1)
        prompt("y pulsa Intro")
        // Change cell geometry through a real shortcut. Wait for the PTY
        // to acknowledge the new width before submitting the last step.
        var cols = 0
        var frame: Frame? = null
        runOnMainSync {
            val v = app.currentFocus as TerminalView
            cols = v.cols
            frame = v.frame
        }
        repeat(3) { key(KeyEvent.KEYCODE_EQUALS, KeyEvent.META_CTRL_ON) }
        ui("resized terminal frame") {
            val v = app.currentFocus as? TerminalView ?: return@ui false
            v.cols != cols && v.frame != null && v.frame !== frame
        }
        key(KeyEvent.KEYCODE_ENTER)
        prompt("Entrada OK")
        ui("shell ready after input") { app.currentFocus?.contentDescription?.trimEnd()?.endsWith("nebula $") == true }
        key(KeyEvent.KEYCODE_0, KeyEvent.META_CTRL_ON)
        check(report.length() in 1..1024)
        inputReport = report.readText()
    }

    private fun runChecks() {
        checkStorage()
        val app = startActivitySync(Intent(targetContext, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        val suffix = SystemClock.elapsedRealtimeNanos()
        val report = File(app.filesDir, "input-$suffix.jsonl")
        val keys = File(app.filesDir, "keys-$suffix.jsonl")
        val accent = File(app.filesDir, "test-accent-$suffix")
        val pasted = File(app.filesDir, "test-paste-$suffix")
        fun commit(text: String) {
            runOnMainSync {
                val connection = checkNotNull(app.currentFocus?.onCreateInputConnection(EditorInfo()))
                check(connection.commitText(text, 1))
            }
        }
        try {
            until("shell prompt") {
                var ready = false
                runOnMainSync { ready = app.currentFocus?.contentDescription?.contains("nebula $") == true }
                ready
            }
            checkAppearance(app, ::commit)
            checkInput(app, ::commit, report)
            checkFunctionKeys(app, ::commit, keys)
            commit("echo café > ${accent.name}")
            commit("\n")
            until("UTF-8 data") { accent.exists() && accent.readText().trim() == "café" }

            val commands = "echo one > ${pasted.name}\necho two >> ${pasted.name}\n"
            commit(commands)
            button(android.R.id.button2)
            check(!pasted.exists()) { "Cancelled paste executed" }
            commit(commands)
            check(!pasted.exists()) { "Paste executed without confirmation" }
            button(android.R.id.button1)
            until("both lines after confirmation") {
                pasted.exists() && pasted.readText().trim() == "one\ntwo"
            }
            // File writes may complete before mksh has resumed reading the
            // next line. Send EOF only once the shell is at its prompt again.
            ui("ready for Ctrl+D after paste") {
                app.currentFocus?.contentDescription?.trimEnd()?.endsWith("nebula $") == true &&
                    visible("Código 0 ·") != null
            }
            runOnMainSync { check(findText(app.window.decorView, "^D")?.performClick() == true) }
            until("Ctrl+D") {
                var finished = false
                runOnMainSync { finished = findText(app.window.decorView, "Salida 0 ") != null }
                finished
            }
            val notices = targetContext.getSystemService(NotificationManager::class.java)
            until("notification removed on last exit") { notices.activeNotifications.isEmpty() }
            runOnMainSync { check(findText(app.window.decorView, "＋")?.performClick() == true) }
            until("foreground after new tab") { notices.activeNotifications.size == 1 }
            checkCommands(app, ::commit)
            checkImmediateSwitch(app)
            if (app.resources.configuration.screenWidthDp >= 800) {
                checkPanelPrivacy(app)
                panelReport = "NEBULA_IME_ROUNDTRIP_OK 5 normal 5 private closed fresh\n"
            }
            val notice = notices.activeNotifications.single().notification
            check(notice.flags and android.app.Notification.FLAG_FOREGROUND_SERVICE != 0)
            val action = notice.actions.single()
            check(action.title.toString() == "Detener sesiones")
            action.actionIntent.send()
            until("stop action") {
                var stopped = false
                runOnMainSync { stopped = app.isFinishing || app.isDestroyed }
                stopped && notices.activeNotifications.isEmpty()
            }
            until("empty layout after deliberate stop") {
                TabStore(targetContext).use { it.read().isEmpty() }
            }
        } finally {
            runOnMainSync { if (!app.isFinishing) app.finish() }
            report.delete()
            keys.delete()
            accent.delete()
            pasted.delete()
        }
    }

    private fun checkTalkBack() {
        val manager = targetContext.getSystemService(android.view.accessibility.AccessibilityManager::class.java)
        val service = "com.google.android.marvin.talkback"
        fun running() = manager.isTouchExplorationEnabled &&
            manager.getEnabledAccessibilityServiceList(android.accessibilityservice.AccessibilityServiceInfo.FEEDBACK_ALL_MASK)
                .any { it.resolveInfo.serviceInfo.packageName == service }
        until("TalkBack touch exploration") { running() }
        val app = startActivitySync(Intent(targetContext, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        ui("TalkBack terminal ready") {
            app.hasWindowFocus() && app.currentFocus?.contentDescription?.contains("nebula $") == true
        }
        val focus = android.view.accessibility.AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS
        fun focusView(v: View) {
            if (!v.createAccessibilityNodeInfo().isAccessibilityFocused)
                check(v.performAccessibilityAction(focus, null))
            check(v.createAccessibilityNodeInfo().isAccessibilityFocused)
        }
        runOnMainSync {
            val terminal = app.currentFocus as TerminalView
            val option = checkNotNull(findText(app.window.decorView, "⚙"))
            check(option.contentDescription == "Apariencia")
            focusView(option)
            focusView(terminal)
            check(terminal.hasFocus())
            val connection = terminal.onCreateInputConnection(EditorInfo())
            check(connection.commitText("false", 1))
            check(connection.commitText("\n", 1))
        }
        ui("exit status under TalkBack") { visible("Código 1 ·") != null }
        runOnMainSync {
            val status = checkNotNull(visible("Código 1 ·"))
            check(status.accessibilityLiveRegion == View.ACCESSIBILITY_LIVE_REGION_POLITE)
            focusView(status)
            check(app.currentFocus is TerminalView)
        }
        check(running())
        val notices = targetContext.getSystemService(NotificationManager::class.java)
        stopWhenReady(notices)
        until("stop under TalkBack") {
            app.isFinishing && notices.activeNotifications.isEmpty() &&
                TabStore(targetContext).use { it.read().isEmpty() }
        }
    }

    private fun stopWhenReady(notices: NotificationManager) {
        until("foreground notification with stop action") {
            val actions = notices.activeNotifications.singleOrNull()?.notification?.actions
            val stop = actions?.singleOrNull()?.actionIntent ?: return@until false
            stop.send()
            true
        }
    }

    private fun checkWorkspaces() {
        val home = targetContext.filesDir.canonicalFile
        val base = File(home, "project-probe").apply { mkdirs() }
        val marker = File(base, "count")
        val name = "prueba${SystemClock.elapsedRealtime()}"
        val stored = File(home, ".nebula/workspaces/$name.toml")
        val data = """
            version = 1
            name = "$name"
            columns = true
            split_x = 45
            split_y = 60
            focus = 1
            [[panes]]
            title = "Servicio"
            dir = "project-probe"
            profile = "c"
            startup = "echo once >> count"
        """.trimIndent()
        val bridge = NativeBridge()
        check(bridge.workspace(home.path, "import", "", data) == name)
        val source = stored.readText()
        check(runCatching { bridge.workspace(home.path,"import","",data) }.isFailure)
        val app = startActivitySync(Intent(targetContext, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        fun ready() {
            val start = SystemClock.elapsedRealtime()
            var last = "no sample"
            try {
                ui("project prompt") {
                    projectSamples++
                    val focus = app.currentFocus
                    val view = focus as? TerminalView
                    val prompt = focus?.contentDescription?.contains("nebula $") == true
                    last = "window=${app.hasWindowFocus()} focus=${focus?.javaClass?.simpleName} frame=${view?.frame != null} " +
                        "size=${view?.width}/${view?.height} shown=${view?.isShown} prompt=$prompt " +
                        "finishing=${app.isFinishing} destroyed=${app.isDestroyed} recovery=${visible("Sesiones interrumpidas") != null}"
                    app.hasWindowFocus() && prompt
                }
            } catch (e: IllegalStateException) {
                throw IllegalStateException("project prompt samples=$projectSamples $last", e)
            }
            longestPromptMs = maxOf(longestPromptMs, SystemClock.elapsedRealtime() - start)
        }
        fun send(cmd: String) {
            ready()
            runOnMainSync {
                val connection = checkNotNull(app.currentFocus?.onCreateInputConnection(EditorInfo()))
                check(connection.commitText(cmd,1))
                check(connection.commitText("\n",1))
            }
        }
        fun request() {
            send("neb workspace open $name")
            ui("command preview in foreground") {
                visible("echo once >> count") != null && visible("Abrir sin comandos") != null
            }
        }
        try {
            check(!marker.exists())
            request()
            click("Cancelar")
            ready()
            check(!marker.exists())
            request()
            stored.appendText("\n# modified\n")
            check(runCatching { bridge.workspace(home.path, "verify", name, source) }.isFailure)
            click("Autorizar comandos")
            button(android.R.id.button1)
            ready()
            SystemClock.sleep(500)
            check(!marker.exists())
            ui("changed preview rejected") { visible("Servicio") == null }
            request()
            click("Abrir sin comandos")
            ui("opened without startup") { visible("Servicio") != null && app.hasWindowFocus() }
            send("pwd; echo locale-\$LC_ALL")
            ui("working directory and locale") {
                val s = app.currentFocus?.contentDescription?.toString().orEmpty()
                s.contains("project-probe") && s.contains("locale-C")
            }
            check(!marker.exists())
            request()
            click("Autorizar comandos")
            button(android.R.id.button1)
            until("authorized command ran once") { marker.exists() && marker.readText() == "once\n" }
            ready()
            request()
            click("Abrir sin comandos")
            until("new session opened") { TabStore(targetContext).use { it.read().size == 4 } }
            check(marker.readText() == "once\n")
            val notices = targetContext.getSystemService(NotificationManager::class.java)
            stopWhenReady(notices)
            until("workspace sessions stopped") {
                app.isFinishing && notices.activeNotifications.isEmpty() &&
                    TabStore(targetContext).use { it.read().isEmpty() }
            }
        } finally {
            stored.delete()
            marker.delete()
        }
    }

    override fun onStart() {
        upgrade?.let { phase ->
            val result = runCatching { UpgradeProbe(this).run(phase) }
            finish(if (result.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
                Bundle().apply { putString("stream", result.getOrElse { it.stackTraceToString() }) })
            return
        }
        capacity?.let { phase ->
            val result = runCatching {
                checkStorage()
                damagedStorage()
                "NEBULA_LAYOUT_V3_OK\nNEBULA_DAMAGED_DB_PRESERVED tabs history read write\n" + CapacityProbe(this).run(phase)
            }
            finish(if (result.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
                Bundle().apply { putString("stream", result.getOrElse { it.stackTraceToString() }) })
            return
        }
        if (performance) {
            val result = runCatching { PerformanceProbe(this).run() }
            finish(if (result.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
                Bundle().apply { putString("stream", result.getOrElse { it.stackTraceToString() }) })
            return
        }
        val outcome = runCatching { if (files) checkFiles() else if (projects) checkWorkspaces() else if (talkBack) checkTalkBack() else runChecks() }
        val details = outcome.exceptionOrNull()?.stackTraceToString() ?: if (files) "NEBULA_FILES_OK grant revoke UTF8 conflict cancel 12MiB" else if (projects) "NEBULA_WORKSPACES_OK\nNEBULA_PROJECT_FOCUS samples=$projectSamples max_ms=$longestPromptMs" else if (talkBack) "NEBULA_TALKBACK_FOCUS_OK" else "NEBULA_INPUT_OK NEBULA_HISTORY_OK NEBULA_PRIVATE_OK NEBULA_DISPLAY_OK NEBULA_TAB_KEYS_OK NEBULA_LAYOUT_V3_OK\n${panelReport}NEBULA_KEYS_REPORT\n${keyReport}NEBULA_KEYS_END\nNEBULA_INPUT_REPORT\n${inputReport}NEBULA_INPUT_END"
        finish(if (outcome.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
            Bundle().apply { putString("stream", details) })
    }
}
