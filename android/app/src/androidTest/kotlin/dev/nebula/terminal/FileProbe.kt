package dev.nebula.terminal

import android.app.Instrumentation
import android.content.*
import android.database.Cursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import org.json.JSONObject
import java.io.File

private val document = Uri.parse("content://dev.nebula.terminal.debug.test.document/item")
private const val target = "dev.nebula.terminal.debug"
private const val sample = "ejemplo · 日本 · 🦀"

class TestDocumentGrant : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION
        if (intent.action == "grant") context.grantUriPermission(target, document, flags)
        else context.revokeUriPermission(target, document, flags)
    }
}

class TestDocumentProvider : ContentProvider() {
    override fun onCreate() = true
    override fun getType(uri: Uri) = "text/plain"
    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        check(uri == document && mode == "r")
        val file = File(requireNotNull(context).cacheDir, "fixture.txt")
        file.writeText(sample)
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    }
    override fun query(uri: Uri, fields: Array<out String>?, selection: String?,
        args: Array<out String>?, sort: String?): Cursor? = null
    override fun delete(uri: Uri, where: String?, args: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, where: String?, args: Array<out String>?) = 0
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
}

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
