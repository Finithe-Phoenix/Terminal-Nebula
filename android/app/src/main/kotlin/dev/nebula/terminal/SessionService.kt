package dev.nebula.terminal

import android.app.Application
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Binder
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicReference
import android.widget.Toast

/** Main-thread owner of the PTYs. The activity is only a transient viewer. */
internal class SessionService : Service() {
    inner class LocalBinder : Binder() {
        val service get() = this@SessionService
    }

    private val binder = LocalBinder()
    private val tabs = mutableListOf<Shell>()
    val shells: List<Shell> get() = tabs
    var panels = Panels()
        private set

    fun display(layout: Panels, focus: Shell) {
        check(focus.id in layout.ids && layout.ids.all { id -> tabs.any { it.id == id } })
        panels = layout
        updateViewers()
        focus.unread = false
        selected = focus
        snapshot()
    }

    var selected: Shell? = null
        private set
    private val home by lazy { filesDir.canonicalFile }
    private lateinit var database: TabStore
    private val journal = lazy { CommandLog(applicationContext) }
    private val main = Handler(Looper.getMainLooper())
    private val pending = AtomicReference<List<SavedTab>?>()
    private var previous: List<SavedTab>? = null
    private var restoring = false
    private var disposed = false
    private var storageWarning = false
    // Do not replace a layout we could not read, even if SQLite becomes
    // writable later in this service's lifetime. Retry on a fresh start.
    var layoutAvailable = false
        private set
    var ready = false
        private set
    var onProject: ((String) -> Unit)? = null
    var onReady: (() -> Unit)? = null
    var saved: List<SavedTab> = emptyList()
        private set
    val resumable get() = saved.filter { it.result == null }
    var observer: ((Shell?) -> Unit)? = null
        set(value) {
            field = value
            updateViewers()
        }

    private fun updateViewers() {
        tabs.forEach { it.viewed = observer != null && it.id in panels.ids }
    }

    private var serial = 0
    private var starting = false
    private var foreground = false
    private val state by lazy { getSharedPreferences("sessions", MODE_PRIVATE) }
    var interrupted = 0
        private set

    override fun onCreate() {
        super.onCreate()
        val serviceAt = SystemClock.elapsedRealtimeNanos()
        val opening = takeLayout(application)
        database = opening.store
        io.execute {
            // The same FIFO executor opens and reads the database. Never cache
            // the saved tabs before a service exists or wait on the UI thread.
            val result = runCatching {
                check(opening.available)
                database.read()
            }
            val legacy = state.getInt("live", 0).coerceIn(0, MAX_TABS)
            val loaded = SystemClock.elapsedRealtimeNanos()
            main.post {
                if (disposed) return@post
                (application as NebulaApplication).layoutReady(
                    opening.early, serviceAt, opening.begin, opening.end, loaded)
                saved = result.getOrDefault(emptyList())
                layoutAvailable = result.isSuccess
                if (!layoutAvailable) {
                    Toast.makeText(this, "No se pudieron leer las pestañas guardadas. " +
                        "Las nuevas serán temporales hasta reiniciar Nebula.", Toast.LENGTH_LONG).show()
                }
                interrupted = if (layoutAvailable && saved.isEmpty()) legacy else resumable.size
                ready = true
                onReady?.invoke()
            }
        }
        val channel = NotificationChannel(CHANNEL, "Sesiones locales", NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    override fun onBind(intent: Intent) = binder

    // The UI can be detached while the service still owns twenty live PTYs.
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level > 0) tabs.forEach { it.requestTrim() }
    }

    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
    override fun onLowMemory() {
        super.onLowMemory()
        tabs.forEach { it.requestTrim() }
    }

    private fun warnStorage() {
        if (disposed || storageWarning) return
        storageWarning = true
        Toast.makeText(this, "No se pudieron leer o guardar los datos. Comprueba el almacenamiento.", Toast.LENGTH_LONG).show()
    }

    /** Snapshot only metadata. Never queue a transaction for each terminal frame. */
    fun snapshot() {
        if (!layoutAvailable || !ready || disposed || restoring || interrupted > 0) return
        val publicIds = panels.ids.filter { id -> tabs.any { it.id == id && it.mode != TabMode.PRIVATE } }
        val data = tabs.filter { it.mode != TabMode.PRIVATE }.map { shell ->
            val (rows, cols) = shell.dimensions
            val dir = shell.directory
            val relative = when {
                dir == home.path -> ""
                dir.startsWith(home.path + "/") -> dir.substring(home.path.length + 1).takeIf { it.length <= 4096 }
                else -> null
            }
            SavedTab(shell.id, selected === shell, relative, rows, cols,
                if (shell.finished) shell.frame?.exit?.takeIf { it >= 0 } ?: -1 else null,
                shell.title, publicIds.indexOf(shell.id), panels.columns, panels.x, panels.y)
        }
        if (data == previous) return
        previous = data
        // Keep at most one waiting snapshot behind the transaction in flight.
        if (pending.getAndSet(data) != null) return
        io.execute {
            val latest = pending.getAndSet(null) ?: return@execute
            try {
                database.save(latest)
                if (state.contains("live")) state.edit().remove("live").apply()
            } catch (_: Exception) {
                main.post { previous = null; warnStorage() }
            }
        }
    }

    fun recover(rows: Int, cols: Int, restore: Boolean): Shell {
        check(ready && tabs.isEmpty() && interrupted > 0)
        restoring = true
        interrupted = 0
        var missing = 0
        try {
            if (restore) {
                for (entry in resumable) {
                    val directory = entry.resolve(home)
                    if (directory == null) missing++
                    val shell = open(rows, cols, entry.id, directory ?: home)
                    shell.title = entry.title
                    if (entry.selected) selected = shell
                }
            }
            val order = if (restore) resumable.filter { it.slot >= 0 }.sortedBy { it.slot } else emptyList()
            val first = order.firstOrNull()
            if (first != null) {
                panels = Panels(order.take(4).map { it.id }, first.across, first.splitX, first.splitY)
            }
            if (selected == null) selected = tabs.find { it.id == first?.id } ?: tabs.firstOrNull() ?: open(rows, cols)
            panels = panels.select(checkNotNull(selected).id, null)
            if (missing > 0) {
                Toast.makeText(this, "Carpetas no disponibles: $missing. Se usó HOME.", Toast.LENGTH_LONG).show()
            }
            saved = emptyList()
            return checkNotNull(selected)
        } finally {
            restoring = false
            updateViewers()
            recordCount()
        }
    }

    fun canOpen(count: Int) = count in 1..(MAX_TABS - tabs.size)

    fun open(rows: Int, cols: Int, id: Int = serial + 1, directory: File = home, mode: TabMode = TabMode.NORMAL,
             pane: org.json.JSONObject? = null, remote: SshProfile? = null): Shell {
        require(remote == null || (mode == TabMode.PRIVATE && pane == null))
        check(ready && interrupted == 0 && canOpen(1))
        serial = maxOf(serial, id)
        val shell = Shell(id, home.path, applicationInfo.nativeLibraryDir,
            rows, cols, directory.path, mode, ::reported, ::updated, ::preview, pane, remote)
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

    private fun preview(tab: Shell, name: String) {
        if (tab === selected && tab.mode != TabMode.PRIVATE && !disposed) onProject?.invoke(name)
    }

    // Open fresh PTYs. The layout is committed once and existing shells stay live.
    fun openProject(spec: org.json.JSONObject, run: Boolean, rows: Int, cols: Int): Shell {
        val panes = spec.getJSONArray("panes")
        require(canOpen(panes.length())) { "Faltan pestañas libres. Cierra las que ya no necesites." }
        val created = mutableListOf<Shell>()
        val previous = selected
        val oldLayout = panels
        restoring = true
        try {
            for (i in 0 until panes.length()) {
                val pane = panes.getJSONObject(i)
                if (!run) pane.remove("startup")
                val shell = open(rows, cols, directory = File(home, pane.getString("dir")), pane = pane)
                shell.title = pane.getString("title")
                created.add(shell)
            }
            val focus = created[spec.getInt("focus") - 1]
            display(Panels(created.map { it.id }, spec.getBoolean("columns"),
                spec.getInt("split_x"), spec.getInt("split_y")), focus)
            return focus
        } catch (failure: Exception) {
            created.forEach { close(it) }
            panels = oldLayout
            selected = previous
            throw failure
        } finally {
            restoring = false
            updateViewers()
            recordCount()
        }
    }

    private fun reported(tab: Shell, result: CommandResult) {
        if (disposed || tab !in tabs) return
        if (tab.mode == TabMode.RECORDED && !result.pending && result.command.isNotBlank()) {
            io.execute {
                try {
                    journal.value.append(tab.mode, result)
                } catch (_: Exception) {
                    main.post { warnStorage() }
                }
            }
        }
        observer?.invoke(tab)
    }

    fun loadLog(change: (CommandLog) -> Unit = {}, done: (List<Entry>) -> Unit) {
        if (disposed) return
        io.execute {
            val rows = runCatching { change(journal.value); journal.value.entries() }
            main.post {
                if (!disposed) {
                    if (rows.isFailure) warnStorage()
                    done(rows.getOrDefault(emptyList()))
                }
            }
        }
    }

    private fun updated(tab: Shell) {
        if (tab !in tabs) return
        if (tab.takeOutput() && tab !== selected && tab.mode != TabMode.PRIVATE) tab.unread = true
        // Layout, titles and dimensions are saved by their own setters.
        // PTY output alone changes neither the database nor the notification.
        val dir = tab.directory
        if (tab.finished) recordCount()
        else if (tab.reportedDirectory != dir) {
            tab.reportedDirectory = dir
            snapshot()
        }
        observer?.invoke(tab)
    }

    fun close(tab: Shell) {
        if (!tabs.remove(tab)) return
        tab.send(close = true)
        panels = panels.remove(tab.id)
        if (tab === selected) selected = tabs.find { it.id in panels.ids } ?: tabs.lastOrNull()
        selected?.let { panels = panels.select(it.id, null) }
        updateViewers()
        recordCount()
    }

    fun stopSessions() {
        tabs.forEach { it.send(close = true) }
        tabs.clear()
        panels = Panels()
        selected = null
        recordCount()
        observer?.invoke(null)
        stopSelf()
    }

    private fun live() = tabs.count { !it.finished }

    // Opening a project or restoring many PTYs should emit one notification.
    private val updateNotice = Runnable {
        val count = live()
        if (foreground && !disposed && count > 0) {
            getSystemService(NotificationManager::class.java).notify(ID, notification(count))
        }
    }

    private fun recordCount() {
        if (restoring) return
        val count = live()
        snapshot()
        if (!foreground) return
        main.removeCallbacks(updateNotice)
        if (count > 0) {
            main.postDelayed(updateNotice, 300)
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
        disposed = true
        main.removeCallbacks(updateNotice)
        observer = null
        onReady = null
        io.execute {
            database.close()
            if (journal.isInitialized()) journal.value.close()
        }
        // Preserve the marker on unexpected service destruction.
        tabs.forEach { it.send(close = true) }
        tabs.clear()
        super.onDestroy()
    }

    // The worker only opens the database. An open failure takes the same
    // temporary-session path as a failed read and never schedules a save.
    private class Opening(app: Application, val early: Boolean) : Runnable {
        val store = TabStore(app)
        var begin = 0L
        var end = 0L
        var available = false

        override fun run() {
            begin = SystemClock.elapsedRealtimeNanos()
            available = runCatching { store.readableDatabase }.isSuccess
            end = SystemClock.elapsedRealtimeNanos()
        }
    }

    companion object {
        // Ordered across rapid detach, stop and rebind of different services.
        private val io = Executors.newSingleThreadExecutor()
        // Main-thread only. Transfer ownership once, including when the first
        // service starts before MainActivity. Later services open after close.
        private var first: Opening? = null
        private var claimed = false

        internal fun prepareFirstLayout(app: Application) {
            if (!claimed && first == null) first = Opening(app, true).also { io.execute(it) }
        }

        private fun takeLayout(app: Application): Opening {
            claimed = true
            val opening = first ?: Opening(app, false).also { io.execute(it) }
            first = null
            return opening
        }

        private const val CHANNEL = "terminal"
        private const val ID = 1
        const val STOP = "dev.nebula.terminal.STOP_SESSIONS"
    }
}
