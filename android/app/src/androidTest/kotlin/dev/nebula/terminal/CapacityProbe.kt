package dev.nebula.terminal

import android.app.Activity
import android.app.Instrumentation
import android.content.ComponentCallbacks2
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.os.IBinder
import android.graphics.Bitmap
import android.os.Debug
import android.os.SystemClock
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.view.inspector.WindowInspector
import android.widget.EditText
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Two separate instrumentation processes on a fresh, disposable emulator. */
internal class CapacityProbe(private val runner: Instrumentation) {
    private val context get() = runner.targetContext
    private val report = StringBuilder()
    private val tabs = mutableListOf<Shell>()
    private lateinit var app: Activity
    private val view get() = app.currentFocus as TerminalView
    private val current get() = checkNotNull((view.parent.parent as PanelGrid).tab(view))
    private fun folder(n: Int) = File(context.filesDir, "slot$n")
    private fun ui(block: () -> Unit) = runner.runOnMainSync(block)

    private fun waitFor(label: String, check: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 25000
        while (SystemClock.elapsedRealtime() < deadline) {
            if (check()) return
            SystemClock.sleep(60)
        }
        error("Timeout waiting for $label")
    }

    private fun ready(label: String, predicate: () -> Boolean = { true }) = waitFor(label) {
        var ok = false
        ui {
            ok = app.hasWindowFocus() && app.currentFocus is TerminalView &&
                view.frame != null && predicate()
        }
        ok
    }

    private fun launch() {
        app = runner.startActivitySync(Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    private fun key(code: Int, shift: Boolean = true) {
        val meta = KeyEvent.META_CTRL_ON or if (shift) KeyEvent.META_SHIFT_ON else 0
        val now = SystemClock.uptimeMillis()
        check(view.dispatchKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0, meta)))
        view.dispatchKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0, meta))
    }

    private fun search(view: View): EditText? {
        if (view is EditText && view.hint in listOf("Nombre o número de pestaña", "Texto exacto en la salida")) return view
        if (view is ViewGroup) for (i in 0 until view.childCount) {
            search(view.getChildAt(i))?.let { return it }
        }
        return null
    }

    private fun pick(term: String, id: Int, capture: Boolean = false) {
        ui { key(KeyEvent.KEYCODE_K) }
        var query: EditText? = null
        waitFor("search focus") {
            ui { query = WindowInspector.getGlobalWindowViews().mapNotNull(::search)
                .firstOrNull { it.isShown && it.hasWindowFocus() } }
            query != null
        }
        if (capture) {
            runner.waitForIdleSync()
            SystemClock.sleep(550)
            val bitmap = checkNotNull(runner.uiAutomation.takeScreenshot())
            File(context.cacheDir, "switcher.png").outputStream().use {
                check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it))
            }
            bitmap.recycle()
        }
        ui {
            query!!.setText(term)
            query!!.onEditorAction(EditorInfo.IME_ACTION_GO)
        }
        ready("choose $term") { current.id == id }
    }

    private fun saved(selected: Int) {
        TabStore(context).use { db ->
            waitFor("20 folders and selected tab $selected") {
                val rows = db.read()
                rows.size == 20 && rows.singleOrNull { it.selected }?.id == selected &&
                    rows.all { it.folder == "slot" + it.id && it.result == null }
            }
        }
    }

    // Simulate the callback on the actual bound service, independent of
    // platform heuristics for delivering memory pressure to foreground apps.
    private fun trim(shells: List<Shell>) {
        val connected = CountDownLatch(1)
        lateinit var owner: SessionService
        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName, binder: IBinder) {
                owner = (binder as SessionService.LocalBinder).service
                connected.countDown()
            }
            override fun onServiceDisconnected(name: ComponentName) = Unit
        }
        check(context.bindService(Intent(context, SessionService::class.java), connection, 0))
        try {
            check(connected.await(10, TimeUnit.SECONDS))
            val pss = Debug.getPss()
            val heap = Debug.getNativeHeapAllocatedSize()
            lateinit var frames: List<Frame?>
            lateinit var before: List<Long>
            ui {
                check(owner.shells == shells)
                frames = shells.map { it.frame }
                before = shells.map { it.trimmedBytes }
                owner.onTrimMemory(ComponentCallbacks2.TRIM_MEMORY_BACKGROUND)
            }
            waitFor("all PTYs compacted") {
                shells.indices.all { shells[it].trimmedBytes > before[it] }
            }
            val released = shells.indices.sumOf { shells[it].trimmedBytes - before[it] }
            val after = Debug.getNativeHeapAllocatedSize()
            report.appendLine("simulated_trim_count=" + shells.size + " trimmed_capacity_bytes=" + released)
            report.appendLine("pss_before_trim_kib=$pss pss_after_trim_kib=" + Debug.getPss() +
                " native_trim_delta_bytes=" + (after - heap))
            ui { shells.forEachIndexed { i, shell -> check(shell.frame === frames[i] && !shell.finished) } }
        } finally {
            context.unbindService(connection)
        }
    }

    private fun searchAll() {
        val missing = CountDownLatch(tabs.size)
        lateinit var frames: List<Frame?>
        val heap = Debug.getNativeHeapAllocatedSize()
        ui {
            frames = tabs.map { it.frame }
            for (shell in tabs) check(shell.find("absent-in-all-tabs", true) { missing.countDown() })
        }
        check(missing.await(15, TimeUnit.SECONDS)) { "Missing completion for a negative query" }
        report.appendLine("misses=20 pss_after_miss_kib=" + Debug.getPss() +
            " native_miss_delta_bytes=" + (Debug.getNativeHeapAllocatedSize() - heap))
        ui {
            tabs.forEachIndexed { i, shell ->
                check(shell.frame === frames[i])
                check(shell.find("mark-dev" + (i + 1) + "-ok", true) {})
            }
        }
        ready("independent matches across all PTYs") {
            tabs.withIndex().all { (i, shell) ->
                val frame = shell.frame
                frame != null && frame.highlighted && frame.offset > 800 &&
                    frame.visible.startsWith("mark-dev" + (i + 1) + "-ok\n1\n2\n")
            }
        }
        report.appendLine("independent_matches=20 pss_after_match_kib=" + Debug.getPss() +
            " native_total_delta_bytes=" + (Debug.getNativeHeapAllocatedSize() - heap))
        for (shell in tabs) check(shell.send(scroll = -100000))
        ready("return after search") {
            tabs.all { it.frame?.offset == 0 && it.frame!!.visible.contains("999\n1000") }
        }
    }

    private fun create() {
        check(MAX_TABS == 20)
        check(TabStore(context).use { it.read().isEmpty() })
        launch()
        ready("first shell") { current.id == 1 }
        report.appendLine("pss_one_kib=" + Debug.getPss())
        for (n in 1..20) {
            if (n > 1) ui { key(KeyEvent.KEYCODE_T) }
            ready("shell $n") { current.id == n && view.frame!!.visible.contains("nebula $") }
            check(folder(n).mkdir())
            ui {
                tabs.add(current)
                if (n == 12) current.title = "Backend"
                check(current.send("cd slot$n && T=dev$n && echo \$\$ \$T > before && echo once >> count\r"))
            }
        }
        saved(20)
        val pids = (1..20).map { n ->
            val row = File(folder(n), "before").readText().trim().split(" ")
            check(row.last() == "dev$n")
            row.first().toInt()
        }
        check(pids.distinct().size == 20)
        ui { check((view.parent.parent as PanelGrid).allocated == 1) }
        report.appendLine("surfaces_for_20_tabs=1")
        report.appendLine("pss_20_kib=" + Debug.getPss())
        ui {
            key(KeyEvent.KEYCODE_T)
            check(current.id == 20)
        }
        saved(20)
        report.appendLine("independent_ptys=20 unique_pids=20 rejected_tab_21=true")
        // Limit simultaneous external tools so this is a test of 20 PTYs.
        for ((i, shell) in tabs.withIndex()) {
            check(shell.send("echo mark-\$T-ok; seq 1 1000; echo done-\$T > loaded\r"))
            waitFor("burst " + (i + 1)) {
                val out = File(folder(i + 1), "loaded")
                out.exists() && out.readText().trim() == "done-dev" + (i + 1)
            }
        }
        ready("all shells after burst") {
            tabs.all { !it.finished && it.frame?.visible?.contains("998\n999\n1000") == true &&
                it.frame!!.visible.trimEnd().endsWith("nebula $") }
        }
        report.appendLine("lines_per_shell=1000 pss_after_output_kib=" + Debug.getPss())
        searchAll()
        for (step in 1..10) {
            for (shell in tabs) check(shell.send(scroll = 50))
            ready("scroll all to " + step * 50) { tabs.all { it.frame?.offset == step * 50 } }
        }
        trim(tabs)
        ready("scroll back by 500 in every PTY") {
            tabs.all { it.frame?.offset == 500 && it.frame!!.visible.contains("499\n500") }
        }
        report.appendLine("scroll_500_verified=20 pss_scrolled_kib=" + Debug.getPss())
        for (shell in tabs) check(shell.send(scroll = -500))
        ready("return to the live prompt") {
            tabs.all { it.frame?.offset == 0 && it.frame!!.visible.contains("999\n1000") }
        }
        pick("backend", 12, capture = true)
        pick("#7", 7)
        saved(7)
        ui { app.finish() }
        waitFor("activity detached") { app.isDestroyed }
        for (shell in tabs) check(shell.send("echo \$\$ \$T > away\r"))
        launch()
        ready("reattach") { current === tabs[6] }
        repeat(20) {
            ui {
                val n = (6 + it) % 20 + 1
                check(current === tabs[n - 1])
                check(view.frame!!.visible.contains("999\n1000"))
                check(current.send("echo \$\$ \$T > after\r"))
                key(KeyEvent.KEYCODE_TAB, shift = false)
            }
        }
        waitFor("same process and state across detach") {
            (1..20).all { n ->
                listOf("away", "after").all {
                    val file = File(folder(n), it)
                    file.exists() && file.readText().trim() == pids[n-1].toString() + " dev$n"
                }
            }
        }
        saved(7)
        report.appendLine("picker_name=true picker_id=true detached_writes=20 same_pid_and_variable=20")
        report.appendLine("NEBULA_CAPACITY_OK")
    }

    private fun restore() {
        saved(7)
        launch()
        waitFor("manual recovery offered") {
            var tapped = false
            ui {
                val button = WindowInspector.getGlobalWindowViews()
                    .mapNotNull { it.findViewById<android.widget.Button>(android.R.id.button1) }
                    .firstOrNull { it.isShown && it.text == "Restaurar" }
                tapped = button?.performClick() == true
            }
            tapped
        }
        ready("restored selection") { current.id == 7 }
        ui { check((view.parent.parent as PanelGrid).allocated == 1) }
        repeat(20) {
            val n = (6 + it) % 20 + 1
            ready("restored $n") { current.id == n && view.frame!!.visible.contains("nebula $") }
            ui {
                check(current.directory == folder(n).canonicalPath)
                check(current.title == if (n == 12) "Backend" else "")
                check(current.send("test -z \"\$T\" && echo \$\$ clean > fresh\r"))
                key(KeyEvent.KEYCODE_TAB, shift = false)
            }
        }
        waitFor("20 fresh shells") {
            (1..20).all { n ->
                val file = File(folder(n), "fresh")
                file.exists() && file.readText().trim().endsWith(" clean")
            }
        }
        val newPids = (1..20).map { n ->
            check(File(folder(n), "count").readText() == "once\n")
            File(folder(n), "fresh").readText().substringBefore(" ").toInt()
        }
        check(newPids.distinct().size == 20)
        saved(7)
        report.appendLine("restored_folders=20 fresh_shells=20 selected=7 preserved_title=true replayed_commands=0")
        report.appendLine("pss_restored_kib=" + Debug.getPss())
        report.appendLine("NEBULA_RESTORE_20_OK")
    }

    private fun history() {
        launch()
        ready("fresh prompt") { view.frame!!.visible.contains("nebula $") }
        report.appendLine("pss_prompt_kib=" + Debug.getPss())
        lateinit var shell: Shell
        val before = File(context.filesDir, "history-before")
        val after = File(context.filesDir, "history-after")
        val start = SystemClock.elapsedRealtime()
        ui {
            shell = current
            check(shell.searchable)
            check(shell.send("echo \$\$ > history-before; echo inicio-\$\$; seq 1 100000; echo fin-\$\$\r"))
        }
        ready("100k lines and prompt") { view.frame!!.visible.contains("100000\nfin-") &&
            view.frame!!.visible.contains("nebula $") }
        val pid = before.readText().trim().toInt()
        report.appendLine("poll_60ms_burst_ms=" + (SystemClock.elapsedRealtime() - start))
        report.appendLine("pss_burst_kib=" + Debug.getPss())
        val native = Debug.getNativeHeapAllocatedSize()
        ui { key(KeyEvent.KEYCODE_G) }
        var field: EditText? = null
        waitFor("output dialog") {
            ui { field = WindowInspector.getGlobalWindowViews().mapNotNull(::search)
                .firstOrNull { it.isShown && it.hasWindowFocus() } }
            field != null
        }
        val searchStart = SystemClock.elapsedRealtime()
        ui {
            field!!.setText("inicio-$pid")
            field!!.onEditorAction(EditorInfo.IME_ACTION_SEARCH)
        }
        ready("highlight above row 65535") {
            view.frame!!.highlighted && view.frame!!.offset > 99000 &&
                view.frame!!.visible.startsWith("inicio-$pid\n1\n2\n")
        }
        report.appendLine("poll_60ms_dialog_to_match_ms=" + (SystemClock.elapsedRealtime() - searchStart))
        // The IME can still resize the grid after focus returns. Each row
        // pulled into the live screen changes the distance to the same hit.
        var initialDistance = 0
        ui { initialDistance = view.frame!!.offset }
        report.appendLine("initial_offset=$initialDistance pss_search_kib=" + Debug.getPss())
        report.appendLine("native_search_delta_bytes=" + (Debug.getNativeHeapAllocatedSize() - native))
        runner.waitForIdleSync()
        SystemClock.sleep(600)
        var distance = 0
        fun matchOffset(): Int {
            val frame = checkNotNull(view.frame)
            check(current === shell && frame === shell.frame)
            check(shell.query == "inicio-$pid" && frame.highlighted && frame.offset > 99000)
            check(frame.visible.startsWith("inicio-$pid\n1\n2\n"))
            return frame.offset
        }
        ui { distance = matchOffset() }
        report.appendLine("offset=$distance resize_delta=" + (distance - initialDistance))
        trim(listOf(shell))
        ui { check(matchOffset() == distance) { "Compaction moved the selected line" } }
        val capture = checkNotNull(runner.uiAutomation.takeScreenshot())
        File(context.cacheDir, "match.png").outputStream().use {
            check(capture.compress(Bitmap.CompressFormat.PNG, 100, it))
        }
        capture.recycle()
        ui { view.scroll(-500) }
        ready("500 rows forward") {
            view.frame!!.offset == distance - 500 && view.frame!!.visible.startsWith("500\n501\n")
        }
        ui { app.finish() }
        waitFor("detached history") { app.isDestroyed }
        launch()
        ready("reattach to same shell") { current === shell && view.frame!!.visible.startsWith("500\n501\n") }
        ui {
            val nodes = ArrayList<View>()
            app.window.decorView.findViewsWithText(nodes, "Toca aquí para volver", View.FIND_VIEWS_WITH_TEXT)
            check(nodes.single().performClick())
        }
        ready("live again") { view.frame!!.offset == 0 && view.frame!!.visible.contains("fin-$pid") }
        check(shell.send("echo \$\$ > history-after\r"))
        waitFor("same PID") { after.exists() && after.readText().trim() == pid.toString() }
        report.appendLine("scroll=500 reattached=true status_return=true same_pid=true")
        report.appendLine("NEBULA_LONG_HISTORY_OK")
        inputPressure(shell, pid)
        rawDiagnostics(shell, pid)
    }

    // The reader waits for a file outside of the PTY, so resuming never
    // depends on getting one more keystroke through an already full queue.
    private fun inputPressure(shell: Shell, pid: Int) {
        val script = File(context.filesDir, "queue-reader.py")
        val gate = File(context.filesDir, "queue-resume")
        val result = File(context.filesDir, "queue-result")
        val after = File(context.filesDir, "queue-after")
        val batches = List(8) { i ->
            val mark = ('a' + i).toString()
            "\u001b[200~" + mark + "ñ".repeat(15993) + mark + "\u001b[201~"
        }
        val expected = batches.joinToString("").toByteArray()
        check(expected.size == 256000)
        check(listOf(script, gate, result, after).none { it.exists() })
        script.writeText("""
            import os, sys, time, tty, termios
            old = tty.setraw(0, termios.TCSANOW)
            try:
                print("QUEUE_PAUSED", flush=True)
                limit = time.monotonic() + 60
                while not os.path.exists("queue-resume"):
                    if time.monotonic() >= limit: raise TimeoutError
                    time.sleep(.02)
                data = sys.stdin.buffer.read(256000)
                with open("queue-result", "wb") as target:
                    target.write(data)
            finally:
                termios.tcsetattr(0, termios.TCSANOW, old)
            print("QUEUE_DONE")
        """.trimIndent())
        try {
            check(shell.send("python3 queue-reader.py\r"))
            ready("reader blocked") { view.frame!!.visible.contains("QUEUE_PAUSED") }
            check(!shell.send("ñ".repeat(17000)))
            for (i in 0..4) waitFor("accept batch $i") { shell.send(batches[i]) }
            // The kernel's PTY capacity can vary. Find the first
            // rejected batch and only retry that whole batch.
            var next = 5
            while (next < batches.size) {
                SystemClock.sleep(350)
                if (!shell.send(batches[next])) break
                next++
            }
            check(next < batches.size) { "Reader did not stall" }
            check(shell.send(scroll = 1))
            ui { check(!shell.finished); app.finish() }
            waitFor("detached with pending input") { app.isDestroyed }
            launch()
            ready("reconnect with full queue") {
                current === shell && !shell.finished && view.frame!!.visible.contains("QUEUE_PAUSED")
            }
            check(!shell.send(batches[next]))
            check(gate.createNewFile())
            for (i in next..7) waitFor("retry batch $i") { shell.send(batches[i]) }
            ready("reader drained") { view.frame!!.visible.contains("QUEUE_DONE") }
            check(result.readBytes().contentEquals(expected))
            check(shell.send("echo \$\$ > queue-after\r"))
            waitFor("responsive after saturation") { after.exists() && after.readText().trim() == pid.toString() }
            report.appendLine("NEBULA_INPUT_PRESSURE_OK bytes=256000 batches=8 utf8=true exact=true " +
                "queued_batches=$next rejected_before_and_after_reattach=true same_pid=true")
        } finally {
            listOf(script, gate, result, after).forEach { it.delete() }
        }
    }

    private fun rawDiagnostics(shell: Shell, pid: Int) {
        fun sendAfter(prompt: String, bytes: String) {
            ready("diagnostic $prompt") { view.frame!!.visible.contains(prompt) }
            check(shell.send(bytes))
        }
        check(shell.send("neb doctor --keys 1 queue-keys.jsonl\r"))
        sendAfter("Pulsa 1", "1")
        sendAfter("Pulsa F1", "\u001bOP")
        sendAfter("Mayús+F5", "\u001b[15;2~")
        sendAfter("Ctrl+Inicio", "\u001b[1;5H")
        sendAfter("Pulsa Insert", "\u001b[2~")
        sendAfter("Alt+Supr", "\u001b[3;3~")
        sendAfter("Ctrl+Espacio", "\u0000")
        sendAfter("Pulsa F12", "\u001b[24~")
        sendAfter("Toca F11", "\u001b[23~")
        sendAfter("Teclas OK", "neb doctor --input 2 queue-cancel.jsonl\r")
        sendAfter("café2 + Intro", "\u0003" + "x".repeat(256))
        ready("cancelled input") {
            view.frame!!.visible.contains("prueba cancelada") &&
                view.frame!!.visible.trimEnd().endsWith("nebula $")
        }
        check(shell.send("echo resumed-\$\$\r"))
        ready("same prompt after raw mode") { view.frame!!.visible.contains("resumed-$pid") }
        report.appendLine("NEBULA_RAW_OK keys=9 cancel=true same_pid=true")
    }

    fun run(phase: String): String {
        when (phase) {
            "history" -> history()
            "create" -> create()
            "restore" -> restore()
            else -> error("Unknown phase")
        }
        return report.toString()
    }
}
