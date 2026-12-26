package dev.nebula.terminal

import android.app.Instrumentation
import android.net.Uri
import android.os.ParcelFileDescriptor
import org.json.JSONObject
import java.io.File

private val document = Uri.parse("content://dev.nebula.terminal.debug.test.document/item")
private const val target = "dev.nebula.terminal.debug"
private const val sample = "ejemplo · 日本 · 🦀"

internal fun Instrumentation.checkFiles() {
    val home = targetContext.filesDir.canonicalFile
    val tmp = File(home, "prueba-${System.nanoTime()}")
    check(tmp.mkdir())
    val bridge = NativeBridge()
    val resolver = targetContext.contentResolver
    fun access(action: String) {
        val command = "am broadcast --user current -f 0x20 -a $action -n $target.test/dev.nebula.terminal.TestDocumentGrant"
        val out = ParcelFileDescriptor.AutoCloseInputStream(uiAutomation.executeShellCommand(command))
            .bufferedReader().use { it.readText() }
        check("Broadcast completed" in out) { out }
    }
    fun run(op: String, name: String, fd: ParcelFileDescriptor? = null, transfer: FileTransfer? = null,
            version: String = "", text: String = ""): JSONObject {
        val spec = JSONObject().put("action", op).put("folder", tmp.name).put("name",name)
            .put("version",version).put("content",text)
        return JSONObject(bridge.files(home.path,spec.toString(),fd?.fd ?: -1,transfer))
    }
    val name = "café 日本 🦀.txt"
    try {
        access("grant")
        requireNotNull(resolver.openFileDescriptor(document, "r")).use { fd ->
            run("import", name, fd, FileTransfer {}.apply { source = fd })
        }
        val local = File(tmp,name)
        check(local.readText() == sample)
        access("revoke")
        val denied = runCatching { resolver.openFileDescriptor(document, "r")?.close() }.exceptionOrNull()
        check(denied is SecurityException || denied is java.io.FileNotFoundException) { "Grant remained active: $denied" }
        check(local.readText() == sample)
        val preview = run("preview",name)
        check(preview.getString("text") == sample)
        local.writeText("newer")
        check(runCatching { run("save",name,version=preview.getString("version"),text="edited") }.isFailure)
        check(local.readText() == "newer")
        val big = File(tmp,"big")
        java.io.RandomAccessFile(big,"rw").use { it.setLength(12L*1024*1024) }
        fun read(copy: String, job: FileTransfer) {
            ParcelFileDescriptor.open(big,ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
                run("import",copy,fd,job)
            }
        }
        lateinit var cancel: FileTransfer
        cancel = FileTransfer { if (it >= 1048576) cancel.signal.cancel() }
        check(runCatching { read("partial", cancel) }.isFailure)
        check(!File(tmp,"partial").exists() && tmp.listFiles()!!.size == 2)
        read("large", FileTransfer {})
        check(File(tmp,"large").length() == big.length())
        check(!run("preview","large").getBoolean("editable"))
        check(runCatching { run("preview","../big") }.isFailure)
    } finally {
        tmp.deleteRecursively()
    }
}
