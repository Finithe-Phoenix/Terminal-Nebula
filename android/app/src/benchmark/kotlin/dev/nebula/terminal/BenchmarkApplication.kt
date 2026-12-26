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
    private var serial = false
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
        serial = activity.intent.getBooleanExtra("serial", false)
        sample = activity.intent.getIntExtra("sample", -1)
        main = activity
    }

    override fun prepareTools() {
        if (!serial) super.prepareTools()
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
        val focus = ViewTreeObserver.OnWindowFocusChangeListener { if (it) root.invalidate() }
        val listener = object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                val view = activity.currentFocus as? TerminalView ?: return true
                if (!activity.hasWindowFocus() || !view.isShown || !view.isHardwareAccelerated) return true
                val shell = (view.parent.parent as? PanelGrid)?.tab(view) ?: return true
                if (shell.finished || view.frame !== shell.frame ||
                    view.frame?.visible?.trimEnd()?.endsWith("nebula $") != true) return true
                check(if (hot) firstShell === shell else firstShell == null)
                firstShell = shell
                val tree = root.viewTreeObserver
                tree.removeOnWindowFocusChangeListener(focus)
                tree.removeOnPreDrawListener(this)
                val readyAt = SystemClock.elapsedRealtimeNanos()
                tree.registerFrameCommitCallback {
                    val committed = SystemClock.elapsedRealtimeNanos()
                    Log.i("NebLaunch", "ready $id ${Process.myPid()} $hot $serial " +
                        "$createdAt $resumedAt $readyAt $committed")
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
