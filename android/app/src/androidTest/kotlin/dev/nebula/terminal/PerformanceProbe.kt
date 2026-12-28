package dev.nebula.terminal

import android.app.Activity
import android.app.Instrumentation
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.graphics.Bitmap
import android.graphics.Rect
import android.os.Debug
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.KeyEvent
import android.view.PixelCopy
import android.view.ViewTreeObserver
import android.view.WindowInsets
import android.view.WindowManager
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.ceil

/** Disposable test install only. No commands, snapshots or logs of user data. */
internal class PerformanceProbe(private val runner: Instrumentation) {
    private lateinit var app: Activity
    private val view get() = app.currentFocus as TerminalView
    private val results = StringBuilder()
    private data class Timing(
        val ns: Long, val preDrawNs: Long, val actionNs: Long, val recorded: Int,
        val readyNs: Long, val receivedNs: Long, val appliedNs: Long
    )
    private val series = linkedMapOf<String, MutableList<Timing>>()

    private fun ui(block: () -> Unit) = runner.runOnMainSync(block)

    private fun ready(label: String, condition: () -> Boolean) {
        val until = SystemClock.elapsedRealtime() + 15000
        while (SystemClock.elapsedRealtime() < until) {
            var ok = false
            ui { ok = app.hasWindowFocus() && app.currentFocus is TerminalView && condition() }
            if (ok) return
            SystemClock.sleep(40)
        }
        error("Timeout waiting for $label")
    }

    private fun key(code: Int, modifiers: Int = 0) {
        val now = SystemClock.uptimeMillis()
        check(view.dispatchKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0, modifiers)))
        view.dispatchKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0, modifiers))
    }

    private fun tab() = key(KeyEvent.KEYCODE_TAB, KeyEvent.META_CTRL_ON)

    // Only count a frame if the right terminal already has the expected echo
    // before drawing. Timeout is a failure, never a discarded slow sample.
    private fun measure(label: String, match: () -> Boolean, action: () -> Unit): Timing {
        val committed = CountDownLatch(1)
        var start = 0L
        var elapsed = 0L
        var preDraw = 0L
        var dispatched = 0L
        var echo: Frame.Timing? = null
        val listener = object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                if (app.currentFocus is TerminalView && match()) {
                    preDraw = System.nanoTime() - start
                    if (label.startsWith("echo ")) echo = checkNotNull(view.frame?.timing)
                    val tree = app.window.decorView.viewTreeObserver
                    tree.removeOnPreDrawListener(this)
                    tree.registerFrameCommitCallback {
                        elapsed = System.nanoTime() - start
                        committed.countDown()
                    }
                }
                return true
            }
        }
        ui {
            app.window.decorView.viewTreeObserver.addOnPreDrawListener(listener)
            start = System.nanoTime()
            action()
            dispatched = System.nanoTime() - start
        }
        if (!committed.await(10, TimeUnit.SECONDS)) {
            ui { app.window.decorView.viewTreeObserver.removeOnPreDrawListener(listener) }
            error("No committed frame for $label")
        }
        var count = 0
        ui { count = view.recordedRuns }
        check(dispatched in 1..preDraw && preDraw <= elapsed)
        val ready = echo?.let { it.ready - start } ?: 0L
        val received = echo?.let { it.received - start } ?: 0L
        val applied = echo?.let { it.applied - start } ?: 0L
        if (echo != null) {
            check(ready in 1..received && received in dispatched..applied && applied <= preDraw)
        }
        return Timing(elapsed, preDraw, dispatched, count, ready, received, applied)
    }

    private fun capture(): Bitmap {
        val done = CountDownLatch(1)
        lateinit var bitmap: Bitmap
        var status = -1
        ui {
            val xy = IntArray(2)
            view.getLocationInWindow(xy)
            val rect = Rect(xy[0], xy[1], xy[0] + view.width, xy[1] + view.height)
            bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            PixelCopy.request(app.window, rect, bitmap, {
                status = it
                done.countDown()
            }, Handler(Looper.getMainLooper()))
        }
        check(done.await(5, TimeUnit.SECONDS) && status == PixelCopy.SUCCESS) { "PixelCopy $status" }
        return bitmap
    }

    // An IME animation can resize both the PTY and PixelCopy source between
    // the two captures. Establish one geometry before comparing renderers.
    private fun settle() {
        var since = 0L
        var last = 0L
        var pending: Frame? = null
        var size = 0 to 0
        ui { app.window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN) }
        ready("stable focused terminal without keyboard") {
            val now = SystemClock.elapsedRealtime()
            val next = view.width to view.height
            val hidden = !view.rootWindowInsets.isVisible(WindowInsets.Type.ime())
            if (!hidden && now - last >= 500) {
                last = now
                app.window.insetsController?.hide(WindowInsets.Type.ime())
            }
            if (!hidden || next != size || view.frame !== pending || !prompt() ||
                shell().dimensions != (view.rows to view.cols)) {
                since = now
                size = next
                pending = view.frame
            }
            now - since >= 800
        }
    }

    private fun compare() {
        settle()
        lateinit var expected: Frame
        var geometry = 0 to 0
        ui {
            expected = checkNotNull(view.frame)
            geometry = view.width to view.height
            results.appendLine("hidden_deferred=true recovered=true grid=" + view.rows + "x" + view.cols)
        }
        draw(false)
        val direct = capture()
        draw(true)
        draw(true)
        val cached = capture()
        var unchanged = false
        ui {
            unchanged = view.frame === expected && geometry == (view.width to view.height) &&
                !view.rootWindowInsets.isVisible(WindowInsets.Type.ime())
        }
        try {
            if (!unchanged || !cached.sameAs(direct)) {
                for ((name, bitmap) in listOf("direct" to direct, "cached" to cached)) {
                    File(runner.targetContext.cacheDir, "$name.png").outputStream().use {
                        bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)
                    }
                }
                error("Frame mismatch, stable=$unchanged direct=${direct.width}x${direct.height} " +
                    "cached=${cached.width}x${cached.height}")
            }
        } finally {
            direct.recycle()
            cached.recycle()
        }
        results.appendLine("stable_geometry=true identical_pixels=true")
    }

    private fun setup() {
        ready("first prompt") { view.frame?.visible?.contains("nebula $") == true }
        settle()
        lateinit var first: Shell
        lateinit var original: android.widget.TextView
        lateinit var background: android.graphics.drawable.Drawable
        ui {
            check(view.isHardwareAccelerated)
            first = shell()
            original = checkNotNull(app.window.decorView.findViewWithTag<android.widget.TextView>(first))
            check(original.isSelected)
            background = checkNotNull(original.background)
            key(KeyEvent.KEYCODE_T, KeyEvent.META_CTRL_ON or KeyEvent.META_SHIFT_ON)
        }
        ready("second prompt") { shell() !== first && prompt() }
        var previous: Frame? = null
        ui {
            check(original.isAttachedToWindow && !original.isSelected && original.background === background)
            first.timeFrames = true
            shell().timeFrames = true
            previous = first.frame
            check(!first.viewed)
            check(first.send("seq 1 120; echo PERF_ONE\r"))
            check(shell().send("seq 1 120; printf '\\033[1;32mPERF_TWO\\033[0m café\\n'\r"))
        }
        ready("background output") {
            first.frame !== previous && first.unread && !first.frame!!.prepared &&
                prompt() && view.frame!!.visible.contains("PERF_TWO café")
        }
        measure("return to hidden shell", { prompt() && view.frame!!.visible.contains("120\nPERF_ONE") }) { tab() }
        ui { check(original.isSelected && original.background === background) }
        measure("return to second shell", { prompt() && view.frame!!.visible.contains("PERF_TWO café") }) { tab() }
        compare()
    }

    private fun shell() = checkNotNull((view.parent.parent as PanelGrid).tab(view))
    private fun prompt() = view.frame?.visible?.trimEnd()?.endsWith("nebula $") == true

    private fun draw(cache: Boolean) = measure("redraw", { true }) {
        view.cache = if (cache) TerminalView.Cache.HISTORY else TerminalView.Cache.DIRECT
        view.invalidate()
    }

    private fun sample(cache: Boolean) {
        val mode = if (cache) "cached" else "direct"
        draw(cache)
        draw(cache)
        repeat(20) { i ->
            val add = i % 2 == 0
            val timing = measure("echo $mode", {
                if (add) view.frame!!.visible.trimEnd().endsWith("nebula $ x") else prompt()
            }) {
                key(if (add) KeyEvent.KEYCODE_X else KeyEvent.KEYCODE_DEL)
            }
            if (i >= 4) series.getOrPut("echo_$mode") { mutableListOf() }.add(timing)
        }
        repeat(20) { i ->
            val marker = if (i % 2 == 0) "120\nPERF_ONE" else "PERF_TWO café"
            val timing = measure("switch $mode", { view.frame!!.visible.contains(marker) }) { tab() }
            if (i >= 4) series.getOrPut("switch_$mode") { mutableListOf() }.add(timing)
        }
    }

    // The old switch path always reapplied the same bit. Reproduce it only
    // here with two normal shells, without a production configuration switch.
    private fun windowSample(refresh: Boolean) {
        val name = if (refresh) "switch_reset" else "switch_reuse"
        draw(true)
        draw(true)
        repeat(20) { i ->
            val marker = if (i % 2 == 0) "120\nPERF_ONE" else "PERF_TWO café"
            val timing = measure(name, { view.frame!!.visible.contains(marker) }) {
                val mask = WindowManager.LayoutParams.FLAG_SECURE
                val flags = app.window.attributes.flags
                check(!view.privateTab && flags and mask == 0)
                if (refresh) app.window.setFlags(flags, mask)
                tab()
            }
            if (i >= 4) series.getOrPut(name) { mutableListOf() }.add(timing)
        }
    }

    private fun scrollHistory() {
        ui {
            check(shell().send("seq 1 100000; printf '\\033[1;32mSCROLL_OK\\033[0m café\\n'\r"))
        }
        ready("numbered history for scroll") {
            prompt() && view.frame!!.visible.contains("100000\nSCROLL_OK café\n")
        }
        settle()
        var top = 0
        lateinit var terminal: TerminalView
        ui {
            terminal = view
            top = view.frame!!.visible.substringBefore('\n').toInt()
            check(top == 100003 - view.rows)
        }
        fun seek(target: Int): Timing {
            var delta = 0
            ui { delta = target - view.frame!!.offset }
            check(delta != 0)
            return measure("scroll to $target", {
                view.frame!!.offset == target && view.frame!!.visible.startsWith((top - target).toString() + "\n")
            }) { view.scroll(delta) }
        }
        // Compare the moved display lists, before a redraw can replace them,
        // with a full recording at exactly the same offset.
        var recorded = 0
        var full = 0
        for (target in listOf(1, 0, 2001, 1999, 90001, 89998)) {
            val base = when (target) {
                2001 -> 1998
                90001 -> 90000
                else -> null
            }
            if (base != null) seek(base)
            draw(true)
            draw(true)
            val moved = seek(target)
            recorded += moved.recorded
            val cached = capture()
            full += draw(false).recorded
            val direct = capture()
            try {
                check(cached.sameAs(direct)) { "Translated rows differ at $target" }
            } finally {
                cached.recycle()
                direct.recycle()
            }
        }
        check(recorded < full)
        results.appendLine("scroll_pixels=6 moved_runs=$recorded full_runs=$full")
        seek(1968)
        val probe = ScrollProbe(runner, app, terminal, top)
        for ((index, mode) in listOf(TerminalView.Cache.SCREEN, TerminalView.Cache.HISTORY,
                TerminalView.Cache.HISTORY, TerminalView.Cache.SCREEN).withIndex()) {
            repeat(2) {
                measure("prime scroll", { true }) {
                    view.cache = mode
                    view.invalidate()
                }
            }
            probe.pass(index, if (index % 2 == 0) 1 else -1, results)
        }
        seek(0)
        ui { check(prompt() && view.frame!!.visible.contains("100000\nSCROLL_OK café\n")) }
        results.appendLine("NEBULA_SCROLL_OK")
    }

    private fun liveStats() {
        // am instrument stops the application before the host gets control back.
        // Keep only aggregate counters and never attach raw window dumps.
        for (service in listOf("gfxinfo", "meminfo")) {
            val command = "dumpsys $service " + runner.targetContext.packageName
            val fd = runner.uiAutomation.executeShellCommand(command)
            val rows = ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().useLines { lines ->
                lines.map { it.trim() }.filter {
                    it.startsWith("Total frames rendered:") || it.startsWith("Janky frames:") ||
                        it.startsWith("95th percentile:") || it.startsWith("TOTAL PSS:")
                }.toList()
            }
            check(rows.isNotEmpty()) { "Missing live counters for $service" }
            rows.forEach { results.appendLine(it) }
        }
    }

    @Suppress("DEPRECATION")
    private fun viewRefresh() = app.windowManager.defaultDisplay.refreshRate

    fun run(): String {
        app = runner.startActivitySync(Intent(runner.targetContext, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        try {
            val debug = app.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0
            check(app.packageName == "dev.nebula.terminal." + if (debug) "debug" else "benchmark")
            check(!Debug.isDebuggerConnected())
            results.appendLine("debuggable=$debug debugger=false refresh_hz=" + viewRefresh())
            setup()
            results.appendLine("pss_before_kib=" + Debug.getPss())
            for (cache in listOf(false, true, true, false)) sample(cache)
            for (reset in listOf(true, false, false, true)) windowSample(reset)
            results.appendLine("pss_after_kib=" + Debug.getPss())
            for ((name, samples) in series) {
                check(samples.size == 32)
                val times = samples.map { it.ns }.sorted()
                val median = (times[15] + times[16]) / 2
                val p95 = times[ceil(times.size * .95).toInt() - 1]
                results.appendLine("$name n=32 median_ns=$median p95_ns=$p95 recorded_runs=" +
                    samples.sumOf { it.recorded })
                results.appendLine(name + "_ns=" + samples.joinToString(",") { it.ns.toString() })
                results.appendLine(name + "_predraw_ns=" + samples.joinToString(",") { it.preDrawNs.toString() })
                results.appendLine(name + "_action_ns=" + samples.joinToString(",") { it.actionNs.toString() })
                if (name.startsWith("echo_")) {
                    results.appendLine(name + "_ready_ns=" + samples.joinToString(",") { it.readyNs.toString() })
                    results.appendLine(name + "_received_ns=" + samples.joinToString(",") { it.receivedNs.toString() })
                    results.appendLine(name + "_applied_ns=" + samples.joinToString(",") { it.appliedNs.toString() })
                }
            }
            check(series.getValue("echo_cached").sumOf { it.recorded } <
                series.getValue("echo_direct").sumOf { it.recorded }) { "No reduction in recorded runs" }
            scrollHistory()
            liveStats()
            return results.appendLine("NEBULA_PERF_OK").toString()
        } finally {
            ui { if (!app.isFinishing) app.finish() }
        }
    }
}
