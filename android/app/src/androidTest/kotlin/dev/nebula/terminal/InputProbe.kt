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
        val details = outcome.exceptionOrNull()?.stackTraceToString() ?: "NEBULA_INPUT_OK"
        finish(if (outcome.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED,
            Bundle().apply { putString("stream", details) })
    }
}
