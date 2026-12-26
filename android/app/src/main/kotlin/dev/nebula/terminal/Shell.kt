package dev.nebula.terminal

import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.system.Os
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread

internal class Frame(bytes: ByteArray) {
    data class Run(val row: Int, val col: Int, val width: Int, val fg: Int, val bg: Int,
                   val style: Int, val text: String)

    private val data = ByteBuffer.wrap(bytes)
    private fun u16() = data.short.toInt() and 65535
    val exit = data.int
    val row = u16()
    val col = u16()
    val modes = data.get().toInt()
    val offset = u16()
    val runs = buildList {
        while (data.hasRemaining()) {
            val y = u16()
            val x = u16()
            val width = u16()
            val fg = data.int or 0xff000000.toInt()
            val bg = data.int or 0xff000000.toInt()
            val style = data.get().toInt()
            val length = u16()
            val text = String(bytes, data.position(), length, Charsets.UTF_8)
            data.position(data.position() + length)
            add(Run(y, x, width, fg, bg, style, text))
        }
    }

    val visible by lazy {
        buildString {
            var y = 0
            var x = 0
            for (run in runs) {
                while (y < run.row) { append('\n'); y++; x = 0 }
                repeat((run.col - x).coerceAtLeast(0)) { append(' ') }
                append(run.text)
                x = run.col + run.width
            }
        }
    }
}

/** One owner per PTY. Wake a blocked poll only on an empty-to-ready transition. */
internal class Shell(val id: Int, home: String, libraries: String, rows: Int, cols: Int,
                     initialDir: String, val mode: TabMode, report: (Shell, CommandResult) -> Unit,
                     update: (Shell) -> Unit, preview: (Shell, String) -> Unit,
                     pane: org.json.JSONObject? = null, val remote: SshProfile? = null) {
    val profile = pane?.optString("profile", "shell") ?: "shell"
    var title = remote?.name.orEmpty()
    var unread = false
    val label: String get() {
        val prefix = when {
            finished -> "Fin"
            remote != null -> "SSH"
            mode == TabMode.RECORDED -> "Hist"
            mode == TabMode.PRIVATE -> "Priv"
            else -> "sh"
        }
        return if (title.isBlank()) "$prefix  $id"
            else if (prefix == "sh") title else "$prefix · $title"
    }

    private val main = Handler(Looper.getMainLooper())
    private val output = java.util.concurrent.atomic.AtomicBoolean()
    fun takeOutput() = output.getAndSet(false)
    private val latest = AtomicReference<Frame?>()
    private val lock = Any()
    private val keys = ByteArrayOutputStream()
    private val pipe = ParcelFileDescriptor.createPipe()
    private var signalled = false
    @Volatile var directory = initialDir
        private set
    val dimensions get() = synchronized(lock) { height to width }
    private var height = rows
    private var width = cols
    private var delta = 0
    private var stopped = false
    var last: CommandResult? = null
        private set
    var frame: Frame? = null
        private set
    var error: String? = null
        private set
    val finished get() = error != null || (frame?.exit ?: -1) >= 0

    fun send(text: String = "", scroll: Int = 0, rows: Int = 0, cols: Int = 0, close: Boolean = false): Boolean =
        synchronized(lock) {
            if (stopped) return false
            val bytes = text.toByteArray()
            if (keys.size() + bytes.size > 32768) return false
            if (rows > 0 && cols > 0) { height = rows; width = cols }
            keys.write(bytes)
            delta += scroll
            stopped = close
            if (!signalled) {
                Os.write(pipe[1].fileDescriptor, byteArrayOf(1), 0, 1)
                signalled = true
            }
            true
        }

    init {
        thread(name = "nebula-pty-$id") {
            try {
                val bridge = NativeBridge()
                var ssh: RemotePty? = null
                try {
                    if (remote != null) {
                        ssh = RemotePty(remote.connect())
                        synchronized(lock) { if (stopped) return@thread }
                        ssh.start(bridge, rows, cols)
                    } else if (pane == null) bridge.open(home, libraries, initialDir, rows, cols, mode.nativeId)
                    else bridge.openPane(home, libraries, pane.toString(), rows, cols)
                    var nextProbe = 0L
                    var dirty = true
                    while (true) {
                        val input: ByteArray
                        val h: Int
                        val w: Int
                        val scroll: Int
                        synchronized(lock) {
                            if (stopped) return@thread
                            if (signalled) {
                                Os.read(pipe[0].fileDescriptor, ByteArray(1), 0, 1)
                                signalled = false
                            }
                            h = height
                            w = width
                            scroll = delta
                            delta = 0
                            input = keys.toByteArray()
                            keys.reset()
                        }
                        ssh?.resize(h, w)
                        val packet = bridge.step(input, h, w, scroll, pipe[0].fd)
                        val events = mutableListOf<CommandResult>()
                        while (true) {
                            val event = bridge.event() ?: break
                            if (event.startsWith("workspace\u0000")) {
                                val name = event.substringAfter('\u0000')
                                main.post { preview(this, name) }
                            } else events.add(CommandResult.parse(event))
                        }
                        if (events.isNotEmpty()) {
                            main.post {
                                for (result in events) {
                                    last = result.copy(command = "")
                                    report(this, result)
                                }
                            }
                        }
                        if (packet != null) dirty = true
                        val now = android.os.SystemClock.elapsedRealtime()
                        if (dirty && now >= nextProbe) {
                            nextProbe = now + 200
                            dirty = false
                            val cwd = bridge.directory()
                            if (cwd != null && cwd != directory) {
                                directory = cwd
                                if (packet == null) main.post { update(this) }
                            }
                        }
                        if (packet == null) continue
                        val next = Frame(packet)
                        if (next.modes and 8 != 0) output.set(true)
                        // Only keep the newest screen during large bursts of output.
                        if (latest.getAndSet(next) == null) {
                            main.post {
                                frame = latest.getAndSet(null)
                                update(this)
                            }
                        }
                        if (next.exit >= 0) break
                    }
                } finally {
                    try { bridge.close() } finally { ssh?.close() }
                }
            } catch (e: Exception) {
                main.post { error = if (remote != null) sshError(e) else e.message ?: "Error de terminal"; update(this) }
            } finally {
                synchronized(lock) {
                    stopped = true
                    pipe.forEach { it.close() }
                }
            }
        }
    }
}
