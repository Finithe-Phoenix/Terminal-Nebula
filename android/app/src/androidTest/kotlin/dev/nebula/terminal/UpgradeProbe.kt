package dev.nebula.terminal

import android.app.Activity
import android.app.Instrumentation
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.os.IBinder
import android.os.SystemClock
import android.system.Os
import android.view.inspector.WindowInspector
import android.widget.Button
import android.widget.TextView
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Test APK only, on a new disposable CI emulator. The seed path uses
 * the classes packaged with version 13, including its original TabStore. */
internal class UpgradeProbe(private val runner: Instrumentation) {
    private val context get() = runner.targetContext
    private val home get() = context.filesDir.canonicalFile
    private val appearance = Appearance(palette = Palette.GREEN, size = 16, noto = true)
    private val panels = Panels(listOf(1, 3), true, 43, 57)
    private val report = StringBuilder()
    private lateinit var owner: SessionService
    private lateinit var app: Activity
    private var serial = 0
    private lateinit var phase: String
    private fun ui(action: () -> Unit) = runner.runOnMainSync(action)

    private fun await(label: String, condition: () -> Boolean) {
        val until = SystemClock.elapsedRealtime() + 25000
        while (SystemClock.elapsedRealtime() < until) {
            if (condition()) return
            SystemClock.sleep(80)
        }
        error("Timeout waiting for $label")
    }

    private fun ready(label: String, condition: () -> Boolean) = await(label) {
        var ok = false
        ui { ok = condition() }
        ok
    }

    private fun file(name: String) = File(home, name)
    private fun command(shell: Shell, text: String, code: Int = 0) {
        val marker = "upgrade-$phase-" + ++serial
        check(!file(marker).exists())
        check(shell.send("$text; echo \$? > \"\$HOME/$marker\"\r"))
        await("step $serial") { file(marker).exists() && file(marker).length() > 0 }
        check(file(marker).readText().trim() == code.toString()) { "Failed $phase step $serial" }
    }

    private fun start() {
        app = runner.startActivitySync(Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        val latch = CountDownLatch(1)
        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName, binder: IBinder) {
                owner = (binder as SessionService.LocalBinder).service
                latch.countDown()
            }
            override fun onServiceDisconnected(name: ComponentName) = Unit
        }
        check(context.bindService(Intent(context, SessionService::class.java), connection, 0))
        try {
            check(latch.await(15, TimeUnit.SECONDS))
            ready("loaded service") { owner.ready }
        } finally {
            context.unbindService(connection)
        }
    }

    private fun prompt(shell: Shell?) = shell?.frame?.visible?.contains("nebula $") == true

    private fun saved(rows: List<SavedTab>): Boolean {
        if (rows.map { it.id } != listOf(1, 2, 3)) return false
        val (first, closed, last) = rows
        return first.folder == "source" && first.title == "Backend" && first.slot == 0 &&
            first.result == null && closed.result == 17 && closed.slot == -1 &&
            last.folder == "logs" && last.title == "Logs" && last.slot == 1 && last.result == null &&
            rows.filter { it.selected } == listOf(last) &&
            rows.all { it.across && it.splitX == 43 && it.splitY == 57 }
    }

    private fun seed() {
        check(!file("source").exists() && !context.getDatabasePath("layout.db").exists())
        appearance.save(context)
        start()
        ready("first terminal") { prompt(owner.selected) }
        lateinit var source: Shell
        ui {
            source = owner.shells.single()
            source.title = "Backend"
        }
        command(source, "mkdir source logs && neb workspace save Equipo source logs && " +
            "neb workspace export Equipo before.toml && cd source && export UPGRADE_TEST=old")
        command(source, "git init -b main && echo 'print(6*7)' > check.py && " +
            "echo fixture > .local && git add check.py && " +
            "git -c user.name=Nebula -c user.email=test@example.invalid commit -m seed && " +
            "git rev-parse HEAD > ../head-before && python3 check.py > ../answer-before")
        command(source, "neb new build && neb run build sh -c 'echo once >> count; exit 17'", 17)
        command(source, "neb list > ../tasks-before && neb tool remove python")
        check(file("answer-before").readText().trim() == "42")
        check(file("tasks-before").readText().contains("build\t17\t"))
        check(file(".nebula-bin/.disabled-python").exists())
        lateinit var closed: Shell
        lateinit var logs: Shell
        ui {
            closed = owner.open(24, 80)
            logs = owner.open(24, 80, directory = file("logs"))
            logs.title = "Logs"
            owner.open(24, 80, mode = TabMode.PRIVATE)
            owner.display(panels, logs)
        }
        ready("other prompts") { prompt(closed) && prompt(logs) }
        command(logs, "export UPGRADE_TEST=old && echo once >> log")
        check(closed.send("exit 17\r"))
        TabStore(context).use { db ->
            await("original layout") { saved(db.read()) }
            check(db.readableDatabase.version == 2)
        }
        report.appendLine("schema=2 panes=2 selected=3 exited=17 private_excluded=true task_exit=17")
    }

    private fun restore() {
        check(Appearance.read(context) == appearance)
        start()
        ready("recovery dialog") {
            val dialog = WindowInspector.getGlobalWindowViews().firstOrNull {
                it.findViewById<Button>(android.R.id.button1)?.text == "Restaurar"
            }
            dialog?.findViewById<TextView>(android.R.id.message)?.text?.contains("Salida 17") == true
        }
        TabStore(context).use { db ->
            check(saved(db.read()))
            check(db.readableDatabase.version == 3 && db.readableDatabase.isDatabaseIntegrityOk)
        }
        ui {
            check(owner.shells.isEmpty())
            val restore = WindowInspector.getGlobalWindowViews()
                .mapNotNull { it.findViewById<Button>(android.R.id.button1) }.single { it.text == "Restaurar" }
            check(restore.performClick())
        }
        ready("new shells") { owner.shells.size == 2 && owner.shells.all(::prompt) }
        lateinit var source: Shell
        lateinit var logs: Shell
        ui {
            check(owner.shells.map { it.id } == listOf(1, 3))
            source = owner.shells.first()
            logs = owner.shells.last()
            check(owner.selected === logs && owner.panels == panels)
            check(source.title == "Backend" && logs.title == "Logs")
        }
        check(file(".nebula-bin/.disabled-python").exists())
        check(!file(".nebula-bin/python3").exists() && !file(".nebula-bin/python").exists())
        command(source, "test -z \"\$UPGRADE_TEST\" && test -f .local && git fsck --full && " +
            "git rev-parse HEAD > ../head-after && neb list > ../tasks-after && neb tool verify")
        command(logs, "test -z \"\$UPGRADE_TEST\" && test -f log && (cd .. && neb workspace export Equipo after.toml)")
        for (name in listOf("head", "tasks")) {
            check(file("$name-before").readText() == file("$name-after").readText())
        }
        check(file("before.toml").readText() == file("after.toml").readText())
        check(file("source/.local").readText() == "fixture\n")
        check(file("source/count").readText() == "once\n" && file("logs/log").readText() == "once\n")
        command(source, "neb tool install python && git show HEAD:check.py | python3 > ../answer-after")
        check(file("answer-after").readText().trim() == "42")
        val libs = File(context.applicationInfo.nativeLibraryDir)
        for ((name, bin) in mapOf("neb" to "cli", "git" to "git", "python3" to "python", "python" to "python")) {
            val target = Os.readlink(file(".nebula-bin/$name").path)
            check(File(target).canonicalFile == File(libs, "libneb_$bin.so").canonicalFile)
        }
        TabStore(context).use { db ->
            await("new layout") { db.read().map { it.id } == listOf(1, 3) }
        }
        report.appendLine("schema=3 integrity_ok=true panes=2 selected=3 private_excluded=true replayed=0")
        report.appendLine("git_head_same=true git_fsck=true workspace_same=true task_17_and_duration_same=true")
        report.appendLine("appearance_same=true hidden_file_same=true python_opt_out=true python_reenabled=true links=4")
    }

    // Exercise the read-failure branch on fixture data after a successful
    // update. Simulate a newer layout format, then restore its version while
    // the temporary shell is still active. It must not write over the old tabs.
    private fun unreadable() {
        check(file("source/count").readText() == "once\n")
        val expected = TabStore(context).use { it.read() }
        check(expected.map { it.id } == listOf(1, 3))
        fun version(from: Int, to: Int) {
            context.openOrCreateDatabase("layout.db", 0, null).use { db ->
                check(db.version == from)
                db.version = to
            }
        }
        version(3, 4)
        try {
            start()
            ready("temporary shell and visible warning") {
                val labels = ArrayList<android.view.View>()
                app.window.decorView.findViewsWithText(labels, "Temporal ·", android.view.View.FIND_VIEWS_WITH_TEXT)
                owner.shells.size == 1 && prompt(owner.selected) && labels.isNotEmpty()
            }
        } finally {
            version(4, 3)
        }
        lateinit var temporary: Shell
        ui {
            temporary = checkNotNull(owner.selected)
            temporary.title = "Temporal"
            owner.snapshot()
        }
        command(temporary, "echo working > temporary-shell")
        check(file("temporary-shell").readText() == "working\n")
        report.appendLine("read_failure=true temporary_shell=true warning=true")
        // A separate instrumentation process checks the final persisted state.
        file("saved-layout").writeText(expected.toString())
    }

    private fun reopen() {
        start()
        ready("saved tabs after read error") { owner.ready && owner.interrupted == 2 }
        ui {
            check(owner.shells.isEmpty())
            check(owner.saved.toString() == file("saved-layout").readText())
            check(owner.saved.map { it.id } == listOf(1, 3))
        }
        report.appendLine("prior_layout_preserved=true manual_recovery=true")
    }

    fun run(phase: String): String {
        this.phase = phase
        check(context.packageName == "dev.nebula.terminal.debug")
        val version = context.packageManager.getPackageInfo(context.packageName, 0).longVersionCode
        report.appendLine("stage=$phase version=$version")
        when (phase) {
            "seed" -> { check(version == 13L); seed() }
            "restore" -> { check(version > 13L); restore() }
            "unreadable" -> { check(version > 13L); unreadable() }
            "reopen" -> { check(version > 13L); reopen() }
            else -> error("Unknown upgrade phase")
        }
        return report.appendLine("NEBULA_UPGRADE_OK $phase").toString()
    }
}
