package dev.nebula.terminal

import android.app.Activity
import android.app.NotificationManager
import android.app.Instrumentation
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.view.inspector.WindowInspector
import android.widget.TextView
import java.io.File

/** Runs only in the test APK. Exercise real IME callbacks without a debug command receiver. */
class InputProbe : Instrumentation() {
    override fun onCreate(arguments: Bundle?) {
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

    private fun checkStorage() {
        val name = "probe.db"
        val rows = listOf(SavedTab(2, true, "demo", 20, 50, null),
            SavedTab(5, false, null, 24, 80, 17))
        try {
            TabStore(targetContext, name).use { db ->
                db.save(rows)
                val failure = runCatching { db.save(rows + rows.first()) }.exceptionOrNull()
                check(failure is android.database.sqlite.SQLiteConstraintException)
                check(db.read() == rows)
                check(runCatching { db.save(List(7) { rows.first() }) }.isFailure)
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
        runOnMainSync { check(app.currentFocus?.contentDescription == "Terminal privada") }
        click("Registro")
        click("Borrar")
        button(android.R.id.button1)
        until("history and favorites cleared") { entries().isEmpty() }
        click("Cerrar")
    }

    private fun runChecks() {
        checkStorage()
        val app = startActivitySync(Intent(targetContext, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        val suffix = SystemClock.elapsedRealtimeNanos()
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
            accent.delete()
            pasted.delete()
        }
    }

    override fun onStart() {
        val outcome = runCatching { runChecks() }
        val details = outcome.exceptionOrNull()?.stackTraceToString() ?: "NEBULA_INPUT_OK NEBULA_HISTORY_OK NEBULA_PRIVATE_OK"
        finish(if (outcome.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
            Bundle().apply { putString("stream", details) })
    }
}
