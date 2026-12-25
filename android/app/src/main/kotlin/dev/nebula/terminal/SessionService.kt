package dev.nebula.terminal

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Binder
import android.os.Build
import android.widget.Toast

/** Main-thread owner of the PTYs. The activity is only a transient viewer. */
internal class SessionService : Service() {
    inner class LocalBinder : Binder() {
        val service get() = this@SessionService
    }

    private val binder = LocalBinder()
    private val tabs = mutableListOf<Shell>()
    val shells: List<Shell> get() = tabs
    var selected: Shell? = null
    var observer: ((Shell?) -> Unit)? = null
    private var serial = 0
    private var starting = false
    private var foreground = false
    private val state by lazy { getSharedPreferences("sessions", MODE_PRIVATE) }
    var interrupted = 0
        private set

    override fun onCreate() {
        super.onCreate()
        interrupted = state.getInt("live", 0)
        val channel = NotificationChannel(CHANNEL, "Sesiones locales", NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    override fun onBind(intent: Intent) = binder

    fun acknowledge() {
        interrupted = 0
        recordCount()
    }

    fun open(rows: Int, cols: Int): Shell {
        check(interrupted == 0 && tabs.size < 6)
        val shell = Shell(++serial, filesDir.canonicalPath, applicationInfo.nativeLibraryDir,
            rows, cols, ::updated)
        tabs.add(shell)
        recordCount()
        if (!foreground && !starting) {
            try {
                startForegroundService(Intent(this, SessionService::class.java))
                starting = true
            } catch (e: IllegalStateException) {
                unavailable()
            } catch (e: SecurityException) {
                unavailable()
            }
        }
        return shell
    }

    private fun updated(tab: Shell) {
        if (tab !in tabs) return
        if (tab.finished) recordCount()
        observer?.invoke(tab)
    }

    fun close(tab: Shell) {
        if (!tabs.remove(tab)) return
        tab.send(close = true)
        if (tab === selected) selected = tabs.lastOrNull()
        recordCount()
    }

    fun stopSessions() {
        tabs.forEach { it.send(close = true) }
        tabs.clear()
        selected = null
        recordCount()
        observer?.invoke(null)
        stopSelf()
    }

    private fun live() = tabs.count { !it.finished }

    private fun recordCount() {
        val count = live()
        state.edit().putInt("live", count).apply()
        if (!foreground) return
        if (count > 0) {
            getSystemService(NotificationManager::class.java).notify(ID, notification(count))
        } else {
            stopForeground(STOP_FOREGROUND_REMOVE)
            foreground = false
            stopSelf()
        }
    }

    private fun notification(count: Int): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1,
            Intent(this, SessionService::class.java).setAction(STOP), PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.terminal_status)
            .setContentTitle(if (count == 1) "1 sesión local" else "$count sesiones locales")
            .setContentText("Toca para volver a Nebula")
            .setContentIntent(open)
            .setOngoing(true)
            .apply { if (Build.VERSION.SDK_INT >= 31) setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE) }
            .setOnlyAlertOnce(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .addAction(Notification.Action.Builder(null, "Detener sesiones", stop).build())
            .build()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            stopSessions()
        } else {
            starting = false
            val count = live()
            try {
                val notice = notification(count)
                if (Build.VERSION.SDK_INT >= 34) {
                    startForeground(ID, notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
                } else {
                    startForeground(ID, notice)
                }
                foreground = true
                // A very short-lived shell may exit before this callback.
                if (count == 0) recordCount()
            } catch (e: IllegalStateException) {
                unavailable()
            } catch (e: SecurityException) {
                unavailable()
            }
        }
        return START_NOT_STICKY
    }

    private fun unavailable() {
        Toast.makeText(this, "Android restringió el servicio. Mantén Nebula abierta.", Toast.LENGTH_LONG).show()
        stopSelf()
    }

    override fun onDestroy() {
        observer = null
        // Preserve the marker on unexpected service destruction.
        tabs.forEach { it.send(close = true) }
        tabs.clear()
        super.onDestroy()
    }

    private companion object {
        const val CHANNEL = "terminal"
        const val ID = 1
        const val STOP = "dev.nebula.terminal.STOP_SESSIONS"
    }
}
