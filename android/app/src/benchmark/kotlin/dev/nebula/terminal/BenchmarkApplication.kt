package dev.nebula.terminal

import android.app.Activity
import android.app.Application
import android.content.pm.ApplicationInfo
import android.os.Bundle
import android.os.Process
import android.os.SystemClock
import android.util.Log
import android.view.ViewTreeObserver

/** Benchmark variant only. Never record screen contents, commands or paths. */
class BenchmarkApplication : NebulaApplication(), Application.ActivityLifecycleCallbacks {
    private var early = false
    internal override val prepareLayout get() = early
    private var measured = false

    internal override fun layoutReady(early: Boolean, service: Long, opening: Long, opened: Long, loaded: Long) {
        if (sample < 0) return
        val delivered = SystemClock.elapsedRealtimeNanos()
        check(early == prepareLayout && !measured)
        measured = true
        Log.i("NebLaunch", "layout $sample $early $service $opening $opened $loaded $delivered")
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
        early = activity.intent.getBooleanExtra("early", false)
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
                if (firstPass == 0L) firstPass = now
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
