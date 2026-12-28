package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.Window
import android.view.WindowManager
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.Executors

/** The controller owns one foreground review. Approval is never persisted. */
internal class Projects(
    private val app: Activity, private val owner: () -> SessionService?,
    private val open: (SessionService, JSONObject, Boolean) -> Unit
) {
    private var dialog: Dialog? = null
    private var exportText: String? = null
    private var serial = 0
    private val main = Handler(Looper.getMainLooper())
    private val home get() = app.filesDir.canonicalFile
    private fun dp(n: Int) = (n * app.resources.displayMetrics.density).toInt()
    private fun note(s: String) = Toast.makeText(app, s, Toast.LENGTH_LONG).show()
    private fun call(action: String, name: String = "", data: String = "") =
        NativeBridge().workspace(home.path, action, name, data)

    fun dismiss() {
        serial++
        dialog?.dismiss()
        dialog = null
    }

    private fun show(next: Dialog) {
        dialog?.dismiss()
        dialog = next
        next.show()
    }

    private fun <T> work(job: () -> T, done: (T) -> Unit) {
        val ticket = ++serial
        io.execute {
            val result = runCatching(job)
            main.post {
                if (ticket != serial || app.isFinishing || app.isDestroyed) return@post
                runCatching { done(result.getOrThrow()) }.onFailure {
                    note(it.message ?: "No se pudo completar la operación")
                }
            }
        }
    }

    fun list() {
        val service = owner() ?: return
        work({ JSONArray(call("list")) }) { names ->
            if (owner() !== service) return@work
            val options = mutableListOf("Guardar paneles actuales", "Importar TOML", "Copias cifradas")
            for (i in 0 until names.length()) options.add(names.getString(i))
            show(AlertDialog.Builder(app).setTitle("Proyectos")
                .setItems(options.toTypedArray()) { _, i ->
                    when (i) {
                        0 -> save(service)
                        1 -> pick(null)
                        2 -> app.startActivity(Intent(app, BackupActivity::class.java))
                        else -> review(options[i])
                    }
                }.setNegativeButton("Cerrar", null).create())
        }
    }

    private fun save(service: SessionService) {
        val layout = service.panels
        val tabs = layout.ids.map { id -> service.shells.first { it.id == id } }
        if (tabs.isEmpty() || tabs.any { it.finished || it.mode == TabMode.PRIVATE }) {
            note("Usa solo paneles activos y no privados para guardar un proyecto")
            return
        }
        val field = EditText(app).apply {
            hint = "Nombre del proyecto"
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        }
        val editor = AlertDialog.Builder(app).setTitle("Guardar proyecto")
            .setMessage("Se guardan carpetas y distribución de ${tabs.size} paneles. Las nuevas pestañas abrirán sin historial ni comandos.")
            .setView(FrameLayout(app).apply { setPadding(dp(22), 0, dp(22), 0); addView(field) })
            .setPositiveButton("Guardar", null).setNegativeButton("Cancelar", null).create()
        show(editor)
        field.requestFocus()
        editor.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val name = field.text.toString().trim()
            if (!Regex("[A-Za-z0-9_-]{1,40}").matches(name)) {
                field.error = "Usa de 1 a 40 letras ASCII, números, guiones o guiones bajos"
                return@setOnClickListener
            }
            if (owner() !== service || tabs.any { it.finished || it !in service.shells }) {
                editor.dismiss()
                note("Los paneles cambiaron. Revisa la distribución.")
                return@setOnClickListener
            }
            val focus = tabs.indexOf(service.selected) + 1
            val entries = tabs.map { Triple(it.title.ifBlank { "Panel ${it.id}" }, it.directory, it.profile) }
            editor.dismiss()
            work({
                val panes = JSONArray()
                for ((title, dir, profile) in entries) {
                    val path = File(dir).canonicalFile
                    require(path.startsWith(home)) { "El directorio debe estar dentro de HOME" }
                    panes.put(JSONObject().put("title",title).put("profile",profile)
                        .put("dir", path.relativeTo(home).path.ifEmpty { "." }))
                }
                val spec = JSONObject().put("version",1).put("name",name).put("columns",layout.columns)
                    .put("split_x",layout.x).put("split_y",layout.y).put("focus",focus).put("panes",panes)
                call("save", data = spec.toString())
            }) { note("Proyecto guardado · $it") }
        }
    }

    fun review(name: String) {
        val service = owner() ?: return
        work({ JSONObject(call("preview", name)) }) { loaded ->
            if (owner() !== service || service.interrupted > 0) return@work
            val data = loaded.getJSONObject("spec")
            val source = loaded.getString("source")
            val panes = data.getJSONArray("panes")
            val colors = Appearance.read(app).palette
            val preview = Dialog(app)
            preview.requestWindowFeature(Window.FEATURE_NO_TITLE)
            val body = LinearLayout(app).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(18),dp(18),dp(18),dp(16))
                setBackgroundColor(colors.panel)
            }
            fun text(value: String, size: Int, color: Int, mono: Boolean = false) {
                body.addView(TextView(app).apply {
                    this.text = value
                    textSize = size.toFloat()
                    setTextColor(color)
                    if (mono) typeface = Typeface.MONOSPACE
                    setPadding(0,dp(3),0,dp(3))
                })
            }
            fun button(label: String, primary: Boolean = false, action: () -> Unit) {
                body.addView(Button(app).apply {
                    this.text = label
                    isAllCaps = false
                    setTextColor(if (primary) colors.background else colors.text)
                    background = keycap(if (primary) colors.accent else colors.key,dp(9))
                    minHeight = dp(48)
                    setOnClickListener { action() }
                }, LinearLayout.LayoutParams(-1,-2).apply { topMargin = dp(8) })
            }
            val shape = when (panes.length()) {
                1 -> "Una pestaña"
                2 -> if (data.getBoolean("columns")) "Dos columnas" else "Dos filas"
                3 -> "Tres paneles"
                else -> "Cuadrícula 2 × 2"
            }
            text(name, 22, colors.text)
            text("$shape   ·   Foco ${data.getInt("focus")}", 14, colors.accent)
            var count = 0
            for (i in 0 until panes.length()) {
                val pane = panes.getJSONObject(i)
                text("${i+1}   ${pane.getString("title")}   ·   ${pane.getString("profile")}", 15, colors.text)
                text(pane.getString("dir").let { if (it == ".") "~" else "~/$it" }, 13, colors.muted, true)
                val command = pane.optString("startup")
                if (command.isNotEmpty()) {
                    count++
                    text(command, 14, colors.danger, true)
                }
            }
            fun launch(allow: Boolean) {
                dismiss()
                work({ JSONObject(call("verify", name, source)).getJSONObject("spec") }) { fresh ->
                    if (owner() === service && service.ready && service.interrupted == 0) {
                        if (service.canOpen(fresh.getJSONArray("panes").length())) open(service, fresh, allow)
                        else android.widget.Toast.makeText(app, "Faltan pestañas libres", android.widget.Toast.LENGTH_SHORT).show()
                    }
                }
            }
            if (count > 0) preview.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
            if (count > 0) text("Revisa cada comando. Puede modificar tus archivos.", 14, colors.danger)
            val fits = service.canOpen(panes.length())
            if (fits) {
                button(if (count == 0) "Abrir proyecto" else "Abrir sin comandos", true) { launch(false) }
                if (count > 0) button("Autorizar comandos…") {
                    val confirm = AlertDialog.Builder(app).setTitle("Ejecutar una vez")
                        .setMessage("Se ejecutarán $count comandos de $name con los permisos de Nebula. La autorización caduca al abrir.")
                        .setNegativeButton("Cancelar", null)
                        .setPositiveButton("Ejecutar") { _, _ -> launch(true) }.create()
                    show(confirm)
                }
            } else text("Necesitas ${panes.length()} pestañas libres. Ocultar un panel conserva su proceso.",14,colors.danger)
            button("Exportar TOML") { dismiss(); exportText = source; pick("$name.toml") }
            button("Cancelar") { dismiss() }
            preview.setContentView(ScrollView(app).apply { preferSmoothMotion(); addView(body) })
            preview.window?.setBackgroundDrawableResource(android.R.color.transparent)
            preview.window?.setLayout(minOf(dp(500), app.resources.displayMetrics.widthPixels - dp(20)), -2)
            show(preview)
        }
    }

    @Suppress("DEPRECATION")
    private fun pick(file: String?) {
        val intent = Intent(if (file == null) Intent.ACTION_OPEN_DOCUMENT else Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType(if (file == null) "*/*" else "application/toml")
        if (file != null) intent.putExtra(Intent.EXTRA_TITLE, file)
        runCatching { app.startActivityForResult(intent, if (file == null) IMPORT else EXPORT) }
            .onFailure { note("No se encontró el selector de archivos") }
    }

    fun document(code: Int, uri: Uri) {
        if (uri.scheme != "content") { note("Se requiere un documento de Android"); return }
        if (code == IMPORT) work({
            val data = ByteArrayOutputStream()
            requireNotNull(app.contentResolver.openInputStream(uri)).use { input ->
                val block = ByteArray(4096)
                while (true) {
                    val n = input.read(block)
                    if (n < 0) break
                    require(n > 0 && data.size() + n <= 65536) { "Archivo vacío o mayor de 64 KiB" }
                    data.write(block,0,n)
                }
            }
            call("import", data = data.toByteArray().decodeToString(throwOnInvalidSequence = true))
        }) { note("Proyecto importado · $it") }
        if (code == EXPORT) {
            val source = exportText ?: return note("Vuelve a seleccionar el proyecto")
            exportText = null
            work({
                val doc = requireNotNull(app.contentResolver.openFileDescriptor(uri, "rw"))
                ParcelFileDescriptor.AutoCloseOutputStream(doc).use { stream ->
                    require(doc.statSize == 0L) { "Elige un documento nuevo y vacío" }
                    stream.write(source.toByteArray())
                    stream.flush()
                    doc.fileDescriptor.sync()
                }
            }) { note("Proyecto exportado") }
        }
    }

    private companion object {
        const val IMPORT = 812
        const val EXPORT = 813
        val io = Executors.newSingleThreadExecutor()
    }
}
