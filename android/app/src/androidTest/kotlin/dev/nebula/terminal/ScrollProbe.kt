package dev.nebula.terminal

import android.app.Activity
import android.app.Instrumentation
import android.os.Handler
import android.os.HandlerThread
import android.view.Choreographer
import android.view.FrameMetrics
import android.view.ViewTreeObserver
import android.view.Window
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** One line per animation callback. A slow PTY can combine several requests
 * into one frame. Keep those jumps separate from missed rendering deadlines. */
internal class ScrollProbe(
    private val runner: Instrumentation,
    private val app: Activity,
    private val terminal: TerminalView,
    private val top: Int
) {
    private data class Metric(val vsync: Long, val duration: Long, val deadline: Long, val dropped: Int)

    fun pass(index: Int, step: Int, results: StringBuilder) {
        val done = CountDownLatch(1)
        val worker = HandlerThread("scroll-metrics").apply { start() }
        val samples = mutableListOf<Metric>()
        val metrics = Window.OnFrameMetricsAvailableListener { _, m, dropped ->
            samples.add(Metric(m.getMetric(FrameMetrics.VSYNC_TIMESTAMP),
                m.getMetric(FrameMetrics.TOTAL_DURATION), m.getMetric(FrameMetrics.DEADLINE), dropped))
        }
        val offsets = mutableListOf<Int>()
        val ticks = LongArray(64)
        val start = if (step > 0) 1968 else 2032
        val target = start + ticks.size * step
        var last = start
        var sent = 0
        var end = 0L
        val driver = object : Choreographer.FrameCallback {
            override fun doFrame(time: Long) {
                ticks[sent++] = time
                terminal.scroll(step)
                if (sent < ticks.size) Choreographer.getInstance().postFrameCallback(this)
            }
        }
        val listener = ViewTreeObserver.OnPreDrawListener {
            val frame = checkNotNull(terminal.frame)
            if (frame.offset != last) {
                last = frame.offset
                offsets.add(last)
                check(frame.visible.startsWith((top - last).toString() + "\n"))
                if (last == target) {
                    end = System.nanoTime()
                    terminal.viewTreeObserver.registerFrameCommitCallback { done.countDown() }
                }
            }
            true
        }
        try {
            runner.runOnMainSync {
                check(terminal.frame?.offset == start && terminal === app.currentFocus)
                app.window.addOnFrameMetricsAvailableListener(metrics, Handler(worker.looper))
                terminal.viewTreeObserver.addOnPreDrawListener(listener)
                Choreographer.getInstance().postFrameCallback(driver)
            }
            check(done.await(20, TimeUnit.SECONDS)) { "Scroll did not reach $target" }
            // Give RenderThread time to post the final asynchronous metrics.
            android.os.SystemClock.sleep(200)
        } finally {
            runner.runOnMainSync {
                Choreographer.getInstance().removeFrameCallback(driver)
                terminal.viewTreeObserver.removeOnPreDrawListener(listener)
                app.window.removeOnFrameMetricsAvailableListener(metrics)
            }
            worker.quitSafely()
            worker.join(3000)
        }
        check(!worker.isAlive && sent == ticks.size && last == target)
        val frames = samples.filter { it.vsync in ticks.first()..end }
        check(frames.isNotEmpty()) { "No scroll metrics" }
        val prefix = "scroll_" + index
        results.appendLine(prefix + "_offsets=" + offsets.joinToString(","))
        results.appendLine(prefix + "_ticks=" + ticks.joinToString(","))
        results.appendLine(prefix + "_end=" + end)
        results.appendLine(prefix + "_frames=" + frames.joinToString(",") {
            "${it.vsync}/${it.duration}/${it.deadline}/${it.dropped}"
        })
    }
}
