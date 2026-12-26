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
    private var defer = false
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
        defer = activity.intent.getBooleanExtra("defer", false)
        sample = activity.intent.getIntExtra("sample", -1)
        main = activity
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
        val bounded = defer && !hot
        var firstPass = 0L
        var allowed = 0L
        var seen = 0L
        var skipped = 0
        var lastSkip = 0L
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
                val shell = view?.let { (it.parent.parent as? PanelGrid)?.tab(it) }
                // Only the experimental build may cancel an empty traversal. Never
                // wait for focus to allow drawing: focus can depend on first draw.
                if (allowed == 0L && bounded && view?.frame == null && shell?.finished != true &&
                    skipped < 6 && now - firstPass < 100_000_000L) {
                    lastSkip = now
                    skipped++
                    return false
                }
                if (allowed == 0L) allowed = now
                if (view == null || shell == null || shell.finished || !view.isShown ||
                    !view.isHardwareAccelerated || view.frame !== shell.frame ||
                    view.frame?.visible?.trimEnd()?.endsWith("nebula $") != true) return true
                if (seen == 0L) seen = SystemClock.elapsedRealtimeNanos()
                if (!activity.hasWindowFocus()) return true
                if (focused == 0L) focused = SystemClock.elapsedRealtimeNanos()
                check(if (hot) firstShell === shell else firstShell == null)
                firstShell = shell
                val tree = root.viewTreeObserver
                tree.removeOnWindowFocusChangeListener(focus)
                tree.removeOnPreDrawListener(this)
                val readyAt = SystemClock.elapsedRealtimeNanos()
                tree.registerFrameCommitCallback {
                    val committed = SystemClock.elapsedRealtimeNanos()
                    Log.i("NebLaunch", "ready $id ${Process.myPid()} $hot $defer " +
                        "$createdAt $resumedAt $firstPass $allowed $seen $focused " +
                        "$readyAt $committed $skipped $lastSkip")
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
