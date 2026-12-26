package dev.nebula.terminal

import android.app.Activity
import android.app.Application
import android.content.pm.ApplicationInfo
import android.os.Debug
import android.os.Handler
import android.os.Looper
import android.os.Bundle
import android.os.Process
import android.os.SystemClock
import android.util.Log
import android.view.FrameMetrics
import android.view.ViewTreeObserver
import android.view.Window

/** Benchmark variant only. Never record screen contents, commands or paths. */
class BenchmarkApplication : NebulaApplication(), Application.ActivityLifecycleCallbacks {
    private var measured = false
    private var controls = 0
    private var square = 0

    // One mode per four-launch block. Other benchmark runs have no sample.
    internal override fun keyRadius(radius: Int): Int {
        if (sample < 0) return radius
        val result = if ((sample / 4) % 4 in 1..2) 0 else radius
        controls++
        if (result == 0) square++
        return result
    }

    internal override fun layoutReady(service: Long, opening: Long, opened: Long, loaded: Long,
                                      count: Int, previousExit: Int?) {
        if (sample < 0) return
        val delivered = SystemClock.elapsedRealtimeNanos()
        // Log only whether the disposable fixture matches. No tab data.
        val state = when {
            count == 0 -> "empty"
            count == 1 && previousExit == 17 -> "saved"
            else -> "unexpected"
        }
        measured = true
        Log.i("NebLaunch", "layout $sample $state $service $opening $opened $loaded $delivered")
    }
    private var startedAt = 0L
    private var sample = -1
    private var createdAt = 0L
    private var stopped = false
    private var firstShell: Shell? = null
    private var main: Activity? = null

    override fun onCreate() {
        super.onCreate()
        check(applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0)
        registerActivityLifecycleCallbacks(this)
    }

    override fun onActivityPreCreated(activity: Activity, state: Bundle?) {
        if (activity !is MainActivity) return
        createdAt = SystemClock.elapsedRealtimeNanos()
        sample = activity.intent.getIntExtra("sample", -1)
        main = activity
    }

    override fun onActivityPreStarted(activity: Activity) {
        if (activity === main) startedAt = SystemClock.elapsedRealtimeNanos()
    }

    override fun onActivityStopped(activity: Activity) {
        if (activity === main) stopped = true
    }

    override fun onActivityResumed(activity: Activity) {
        if (activity !== main || sample < 0) return
        val hot = stopped
        val id = sample + if (hot) 1 else 0
        val resumedAt = SystemClock.elapsedRealtimeNanos()
        val root = activity.window.decorView
        if (!hot) observeRendering(activity.window, id)
        val beforeStart = startedAt
        var firstPass = 0L
        var seen = 0L
        var focused = if (activity.hasWindowFocus()) resumedAt else 0L
        val focus = ViewTreeObserver.OnWindowFocusChangeListener {
            if (it) {
                if (focused == 0L) focused = SystemClock.elapsedRealtimeNanos()
                root.invalidate()
            }
        }
        val listener = object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                val now = SystemClock.elapsedRealtimeNanos()
                if (firstPass == 0L) {
                    firstPass = now
                    if (!hot) {
                        check(controls > 0 && (square == 0 || square == controls))
                        Log.i("NebLaunch", "caps $id $controls $square")
                        observeFirstDraw(root.viewTreeObserver, id)
                    }
                }
                val view = activity.currentFocus as? TerminalView
                val grid = view?.parent?.parent as? PanelGrid ?: return true
                val shell = grid.tab(view)
                if (shell == null || shell.finished || !view.isShown ||
                    !view.isHardwareAccelerated || view.frame !== shell.frame ||
                    view.frame?.visible?.trimEnd()?.endsWith("nebula $") != true) return true
                if (seen == 0L) seen = SystemClock.elapsedRealtimeNanos()
                if (!activity.hasWindowFocus()) return true
                if (focused == 0L) focused = SystemClock.elapsedRealtimeNanos()
                check(if (hot) firstShell === shell else firstShell == null)
                val count = grid.allocated
                check(count == 1 && measured)
                firstShell = shell
                val tree = root.viewTreeObserver
                tree.removeOnWindowFocusChangeListener(focus)
                tree.removeOnPreDrawListener(this)
                val readyAt = SystemClock.elapsedRealtimeNanos()
                tree.registerFrameCommitCallback {
                    val committed = SystemClock.elapsedRealtimeNanos()
                    Log.i("NebLaunch", "ready $id ${Process.myPid()} $hot $count " +
                        "$createdAt $beforeStart $resumedAt $firstPass $seen $focused " +
                        "$readyAt $committed")
                }
                return true
            }
        }
        root.viewTreeObserver.addOnWindowFocusChangeListener(focus)
        root.viewTreeObserver.addOnPreDrawListener(listener)
    }

    // Copy durations immediately. Android recycles the FrameMetrics object.
    // Listen only to the first report of a new main window in the startup test.
    private fun observeRendering(window: Window, id: Int) {
        val listener = object : Window.OnFrameMetricsAvailableListener {
            private var sent = false
            override fun onFrameMetricsAvailable(w: Window, frame: FrameMetrics, dropped: Int) {
                if (sent) return
                sent = true
                val metrics = intArrayOf(
                    FrameMetrics.FIRST_DRAW_FRAME, FrameMetrics.LAYOUT_MEASURE_DURATION,
                    FrameMetrics.DRAW_DURATION, FrameMetrics.SYNC_DURATION,
                    FrameMetrics.COMMAND_ISSUE_DURATION, FrameMetrics.SWAP_BUFFERS_DURATION,
                    FrameMetrics.GPU_DURATION, FrameMetrics.TOTAL_DURATION
                ).joinToString(" ") { frame.getMetric(it).toString() }
                w.removeOnFrameMetricsAvailableListener(this)
                Log.i("NebLaunch", "render $id $dropped $metrics")
            }
        }
        window.addOnFrameMetricsAvailableListener(listener, Handler(Looper.getMainLooper()))
    }

    // In this APK only, time the first traversal, not just the later frame
    // that contains the focused prompt. The next message runs once control
    // returns to the main looper. Wall time can include yielding to Android.
    private fun observeFirstDraw(tree: ViewTreeObserver, id: Int) {
        val handler = Handler(Looper.getMainLooper())
        val listener = object : ViewTreeObserver.OnDrawListener {
            private var sent = false
            override fun onDraw() {
                if (sent) return
                sent = true
                val draw = SystemClock.elapsedRealtimeNanos()
                val cpu = Debug.threadCpuTimeNanos()
                handler.postAtFrontOfQueue {
                    val returned = SystemClock.elapsedRealtimeNanos()
                    val cpuTime = Debug.threadCpuTimeNanos() - cpu
                    if (tree.isAlive) tree.removeOnDrawListener(this)
                    Log.i("NebLaunch", "draw $id $draw $returned $cpuTime")
                }
            }
        }
        tree.addOnDrawListener(listener)
        tree.registerFrameCommitCallback {
            val committed = SystemClock.elapsedRealtimeNanos()
            Log.i("NebLaunch", "first $id $committed")
        }
    }

    override fun onActivityCreated(activity: Activity, state: Bundle?) {}
    override fun onActivityStarted(activity: Activity) {}
    override fun onActivityPaused(activity: Activity) {}
    override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) {}
    override fun onActivityDestroyed(activity: Activity) {
        if (activity === main) {
            main = null
            firstShell = null
            stopped = false
        }
    }
}
