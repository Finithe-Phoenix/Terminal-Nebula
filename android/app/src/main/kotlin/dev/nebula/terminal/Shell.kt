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
                   val style: Int, val text: String) {
        fun matches(other: Run, shift: Int): Boolean =
            row + shift == other.row && col == other.col && width == other.width &&
                fg == other.fg && bg == other.bg && style == other.style && text == other.text
    }

    private fun ByteBuffer.u16() = short.toInt() and 65535
    // Attached only during an instrumented run. Coalesced frames must keep
    // their own timestamps so the probe measures the actual displayed echo.
    class Timing(val ready: Long, var received: Long = 0, var applied: Long = 0)
    var timing: Timing? = null
    val exit: Int
    val row: Int
    val col: Int
    val modes: Int
    val offset: Int
    var matchText = ""
    val highlighted get() = modes and 32 != 0

    init {
        val header = ByteBuffer.wrap(bytes)
        exit = header.int
        row = header.u16()
        col = header.u16()
        modes = header.get().toInt()
        offset = header.u16() + ((modes and 16) shl 12)
    }

    // A hidden shell needs the header for status, not thousands of strings.
    // Lazy releases the packet after decoding. AtomicReference publishes a
    // fully prepared visible frame, otherwise only the main thread decodes it.
    private val decoded = lazy(LazyThreadSafetyMode.NONE) {
        val data = ByteBuffer.wrap(bytes)
        data.position(11)
        buildList {
            while (data.hasRemaining()) {
                val y = data.u16()
                val x = data.u16()
                val width = data.u16()
                val fg = data.int or 0xff000000.toInt()
                val bg = data.int or 0xff000000.toInt()
                val style = data.get().toInt()
                val length = data.u16()
                val text = String(bytes, data.position(), length, Charsets.UTF_8)
                data.position(data.position() + length)
                add(Run(y, x, width, fg, bg, style, text))
            }
        }
    }

    val runs by decoded
    val prepared get() = decoded.isInitialized()

    val visible by lazy(LazyThreadSafetyMode.NONE) {
        buildString((runs.size * 32).coerceAtMost(4096)) {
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

private const val KEY_LIMIT = 32 * 1024
private val NO_KEYS = ByteArray(0)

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

    // Keep PTY events in FIFO order on one handler, but allow ready echoes
    // to reach the pending traversal across a ViewRoot sync barrier.
    private val main = Handler.createAsync(Looper.getMainLooper())
    private val output = java.util.concurrent.atomic.AtomicBoolean()
    fun takeOutput() = output.getAndSet(false)
    private val latest = AtomicReference<Frame?>()
    private val lock = Any()
    private val keys = ByteArrayOutputStream()
    private val pipe = ParcelFileDescriptor.createPipe()
    private var signalled = false
    @Volatile var viewed = false
    @Volatile var timeFrames = false
    var reportedDirectory = initialDir
    @Volatile var directory = initialDir
        private set
    val dimensions get() = synchronized(lock) { height to width }
    private var height = rows
    private var width = cols
    private var delta = 0
    private class Search(val query: String, val older: Boolean, val missing: () -> Unit)
    private var pending: Search? = null
    val query get() = frame?.matchText.orEmpty()
    val searchable get() = remote == null && mode != TabMode.PRIVATE && !finished

    fun find(text: String, older: Boolean, missing: () -> Unit): Boolean = synchronized(lock) {
        if (!searchable || stopped || pending != null) return false
        pending = Search(text, older, missing)
        send()
    }
    private var trimPending = false
    @Volatile var trimmedBytes = 0L
        private set

    fun requestTrim() = synchronized(lock) {
        if (!stopped && !trimPending) {
            trimPending = true
            wake()
        }
    }

    private fun wake() {
        if (!signalled) {
            Os.write(pipe[1].fileDescriptor, byteArrayOf(1), 0, 1)
            signalled = true
        }
    }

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
            val room = KEY_LIMIT - keys.size()
            if (text.length > room) return false
            val bytes = if (text.isEmpty()) NO_KEYS else text.toByteArray()
            if (bytes.size > room) return false
            if (rows > 0 && cols > 0) { height = rows; width = cols }
            keys.write(bytes)
            delta = (delta.toLong() + scroll).coerceIn(-100000L, 100000L).toInt()
            stopped = close
            wake()
            true
        }

    init {
        var activeQuery = ""
        fun publish(next: Frame) {
            if (!next.highlighted) activeQuery = ""
            next.matchText = activeQuery
            // The visible view needs the accessibility text on every frame.
            // Prepare it before publication and never build it for private tabs.
            if (viewed) {
                if (mode == TabMode.PRIVATE) next.runs else next.visible
            }
            if (next.modes and 8 != 0) output.set(true)
            // Keep only the newest screen, including searches during bursts.
            if (timeFrames) next.timing = Frame.Timing(System.nanoTime())
            if (latest.getAndSet(next) == null) {
                main.post {
                    val current = checkNotNull(latest.getAndSet(null))
                    current.timing?.received = System.nanoTime()
                    frame = current
                    update(this)
                    current.timing?.applied = System.nanoTime()
                }
            }
        }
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
                    // Only this worker writes to the native FIFO. Subtract
                    // handed-off bytes and refresh the conservative lower
                    // bound only when another full batch may not fit.
                    var room = bridge.inputRoom()
                    while (true) {
                        if (room < KEY_LIMIT) room = bridge.inputRoom()
                        val input: ByteArray
                        val h: Int
                        val w: Int
                        val scroll: Int
                        val request: Search?
                        val trim: Boolean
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
                            request = pending
                            pending = null
                            // Keep the entire batch (including paste markers)
                            // until it fits. Empty steps still drain the PTY
                            // and handle resize, close, scroll and trim.
                            if (keys.size() in 1..room) {
                                input = keys.toByteArray()
                                keys.reset()
                                room -= input.size
                            } else input = NO_KEYS
                            trim = trimPending
                            trimPending = false
                        }
                        ssh?.resize(h, w)
                        if (request != null && input.isEmpty()) {
                            val result = bridge.search(request.query, request.older)?.let(::Frame)
                            if (result == null) main.post { request.missing() }
                            else {
                                activeQuery = request.query
                                publish(result)
                            }
                        }
                        // An idle step can block. Send queued keys immediately, but
                        // compact before polling when pressure is the only event.
                        if (trim && input.isEmpty()) trimmedBytes += bridge.compact()
                        val packet = bridge.step(input, h, w, scroll, pipe[0].fd)
                        if (trim && input.isNotEmpty()) trimmedBytes += bridge.compact()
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
                        publish(next)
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
