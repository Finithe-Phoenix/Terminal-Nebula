package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Typeface
import android.net.Uri
import android.os.*
import android.provider.OpenableColumns
import android.text.InputType
import android.text.TextUtils
import android.text.format.Formatter
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.InputMethodManager
import android.widget.*
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.Executors

/** JNI calls onBytes synchronously on the worker, while the document is open. */
internal class FileTransfer(private val update: (Long) -> Unit) {
    val signal = CancellationSignal()
    var source: ParcelFileDescriptor? = null
    private var last = -1L
    fun onBytes(count: Long, done: Boolean): Boolean {
        if (signal.isCanceled) return false
        if (done) {
            try { source?.checkError() } catch (_: IOException) { return false }
        }
        if (done || count / 1048576 != last) {
            last = count / 1048576
            update(count)
        }
        return !signal.isCanceled
    }
}

class FilesActivity : Activity() {
    private val look by lazy { Appearance.read(this) }
    private val colors get() = look.palette
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val bridge by lazy { NativeBridge() }
    private var folder = ""
    private var hidden = false
    private var name = ""
    private var file: JSONObject? = null
    private var editor: EditText? = null
    private var transfer: FileTransfer? = null
    private var busy = false
    private var exporting: JSONObject? = null
    private var items = emptyList<JSONObject>()
    private lateinit var nav: TextView
    private lateinit var path: TextView
    private lateinit var status: TextView
    private lateinit var stop: TextView
    private lateinit var list: ListView
    private lateinit var rail: LinearLayout
    private lateinit var detail: LinearLayout
    private lateinit var toggle: TextView
    private val wide get() = resources.configuration.screenWidthDp >= 760
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun row() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    private fun grow() = LinearLayout.LayoutParams(0, -2, 1f)
    private fun fill() = LinearLayout.LayoutParams(-1, 0, 1f)
    private fun size(bytes: Long) = Formatter.formatShortFileSize(this, bytes)
    private fun label(s: String, sp: Int = 14, color: Int = colors.text) = TextView(this).apply {
        text = s
        textSize = sp.toFloat()
        setTextColor(color)
        gravity = Gravity.CENTER_VERTICAL
        isSaveEnabled = false
    }
    private fun key(s: String, primary: Boolean = false, click: () -> Unit) =
        label(s, 14, if (primary) colors.background else colors.accent).apply {
            minHeight = dp(48)
            minWidth = dp(48)
            setPadding(dp(12), dp(5), dp(12), dp(5))
            gravity = Gravity.CENTER
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            background = keycap(if (primary) colors.accent else colors.key, dp(11))
            isFocusable = true
            setOnClickListener { if (!busy || this === stop) click() }
        }
    private fun LinearLayout.pad(n: Int) = setPadding(dp(n), dp(n), dp(n), dp(n))
    private fun LinearLayout.gap(n: Int = 8) = addView(Space(context), dp(n), dp(n))
    private fun notify(s: String, failed: Boolean = false) {
        status.setTextColor(if (failed) colors.danger else colors.muted)
        status.text = s
        status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
    }
    private fun refreshLayout() {
        val split = wide && editor == null
        rail.visibility = if (split || file == null) View.VISIBLE else View.GONE
        detail.visibility = if (split || file != null) View.VISIBLE else View.GONE
        rail.layoutParams = LinearLayout.LayoutParams(if (split) dp(320) else -1, -1)
        nav.text = when {
            editor != null -> "‹  Volver"
            !wide && file != null -> "‹  Lista"
            else -> "‹  Terminal"
        }
        path.text = if (folder.isEmpty()) "~" else "~/$folder"
        list.adapter?.let { (it as BaseAdapter).notifyDataSetChanged() }
    }
    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        refreshLayout()
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        folder = state?.getString("folder") ?: intent.getStringExtra("folder").orEmpty()
        hidden = state?.getBoolean("hidden") ?: false
        exporting = state?.getString("export")?.let(::JSONObject)
        val root = column().apply {
            setBackgroundColor(colors.background)
            setOnApplyWindowInsetsListener { view, insets ->
                @Suppress("DEPRECATION")
                view.setPadding(insets.systemWindowInsetLeft + dp(12), insets.systemWindowInsetTop + dp(8),
                    insets.systemWindowInsetRight + dp(12), insets.systemWindowInsetBottom + dp(6))
                insets
            }
        }
        nav = key("‹  Terminal") { if (editor == null && (wide || file == null)) finish() else back() }
        path = label("~", 15, colors.accent).apply {
            typeface = Typeface.MONOSPACE
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.START
            setPadding(dp(6), dp(9), 0, dp(9))
        }
        root.addView(row().apply {
            addView(nav)
            gap(12)
            addView(label("Archivos", 21).apply { setTypeface(Typeface.DEFAULT, Typeface.BOLD) }, grow())
            if (wide) addView(label("NEBULA", 12, colors.muted).apply { letterSpacing = .16f })
        })
        root.gap()
        val content = row()
        root.addView(content, fill())
        rail = column()
        detail = column().apply { setPadding(dp(8), 0, dp(4), 0) }
        content.addView(rail)
        content.addView(detail, LinearLayout.LayoutParams(0, -1, 1f))
        rail.addView(row().apply {
            addView(key("↑") { up() }.apply { contentDescription = "Subir carpeta" })
            addView(path, grow())
            addView(key("↻") { load(folder) }.apply { contentDescription = "Actualizar lista" })
        })
        rail.gap()
        list = ListView(this).apply {
            preferSmoothMotion()
            divider = null
            dividerHeight = dp(5)
            adapter = Entries()
            setOnItemClickListener { _, _, i, _ ->
                if (busy) return@setOnItemClickListener
                val item = items[i]
                val selected = item.getString("name")
                if (item.getBoolean("folder")) load(if (folder.isEmpty()) selected else "$folder/$selected")
                else preview(selected)
            }
        }
        rail.addView(list, fill())
        rail.gap()
        toggle = key("···") {
            hidden = !hidden
            load(folder)
        }
        rail.addView(row().apply {
            addView(key("Importar", true) { pick(false) }, grow())
            gap()
            addView(key("Nuevo") { create() }, grow())
            gap()
            addView(toggle)
        })
        status = label("", 13, colors.muted).apply { maxLines = 3; minHeight = dp(38) }
        stop = key("Cancelar") {
            transfer?.signal?.cancel()
            notify("Cancelando…")
        }.apply { visibility = View.GONE }
        root.addView(row().apply { addView(status, grow()); addView(stop) })
        setContentView(root)
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT
            ) { back() }
        }
        empty()
        load(folder)
    }

    private inner class Entries : BaseAdapter() {
        override fun getCount() = items.size
        override fun getItem(i: Int) = items[i]
        override fun getItemId(i: Int) = i.toLong()
        override fun getView(i: Int, recycled: View?, parent: ViewGroup): View {
            val item = items[i]
            val dir = item.getBoolean("folder")
            val entry = item.getString("name")
            val view = recycled as? LinearLayout ?: row().apply {
                pad(10)
                addView(label("", 12).apply {
                    background = keycap(colors.key, dp(7))
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                    typeface = Typeface.MONOSPACE
                    gravity = Gravity.CENTER
                }, dp(46), dp(38))
                gap(10)
                addView(column().apply {
                    addView(label("", 15).apply { maxLines = 2; ellipsize = TextUtils.TruncateAt.MIDDLE })
                    addView(label("", 12, colors.muted))
                }, grow())
                addView(label("›", 22, colors.muted))
            }
            val active = name == entry && file != null
            if (view.tag != active) {
                view.tag = active
                view.background = keycap(if (active) colors.active else colors.panel, dp(12))
            }
            (view.getChildAt(0) as TextView).apply {
                text = if (dir) "/" else entry.substringAfterLast('.', "TXT").take(4).uppercase()
                setTextColor(if (dir) colors.accent else colors.good)
            }
            val lines = view.getChildAt(2) as LinearLayout
            (lines.getChildAt(0) as TextView).text = entry
            (lines.getChildAt(1) as TextView).text = if (dir) "Carpeta" else size(item.getLong("size"))
            return view
        }
    }

    private fun request(action: String, entry: String = "", base: String = folder) =
        JSONObject().put("folder", base).put("action", action).put("name", entry)
    private fun call(args: JSONObject, descriptor: ParcelFileDescriptor? = null, job: FileTransfer? = null) =
        JSONObject(bridge.files(filesDir.canonicalPath, args.toString(), descriptor?.fd ?: -1, job))

    private fun <T> work(task: () -> T, failure: ((String) -> Unit)? = null, done: (T) -> Unit) {
        if (busy) return
        busy = true
        notify(if (transfer != null) "Copiando…" else "Leyendo…")
        worker.execute {
            val result = runCatching(task)
            main.post {
                if (isFinishing || isDestroyed) return@post
                busy = false
                transfer = null
                stop.visibility = View.GONE
                result.fold(done) { error ->
                    val msg = when (error) {
                        is SecurityException -> "Permiso revocado. Selecciona otra vez el documento."
                        is OperationCanceledException -> "Copia cancelada"
                        else -> error.message?.take(160) ?: "No se pudo abrir el archivo"
                    }
                    notify(msg, true)
                    failure?.invoke(msg)
                }
            }
        }
    }

    private fun load(base: String, message: String? = null) {
        val query = request("list", base = base).put("hidden", hidden)
        work({ call(query) }, {
            if (base.isNotEmpty() && folder == base) load("", "Se abrió la carpeta personal")
        }) { data ->
            folder = base
            val entries = data.getJSONArray("items")
            items = List(entries.length()) { entries.getJSONObject(it) }
            toggle.contentDescription = if (hidden) "Ocultar archivos ocultos" else "Mostrar archivos ocultos"
            toggle.text = if (hidden) "·ON" else "···"
            empty()
            list.setSelection(0)
            notify(message ?: when {
                data.getBoolean("truncated") -> "Se muestran hasta 2 048 entradas"
                items.isEmpty() -> "Carpeta vacía"
                else -> "${items.size} entradas"
            })
        }
    }
    private fun up() {
        if (folder.isNotEmpty()) load(folder.substringBeforeLast('/', "")) else notify("Carpeta personal")
    }
    private fun empty() {
        file = null
        name = ""
        detail.removeAllViews()
        detail.addView(column().apply {
            gravity = Gravity.CENTER
            background = keycap(colors.panel, dp(16))
            addView(label(">_", 34, colors.accent).apply { typeface = Typeface.MONOSPACE })
            gap(12)
            addView(label("Selecciona un archivo", 18))
            gap()
            addView(label("Vista previa y edición local", 14, colors.muted))
        }, fill())
        refreshLayout()
    }
    private fun preview(entry: String) {
        val query = request("preview", entry)
        work({ call(query) }) { showFile(entry, it) }
    }
    private fun showFile(entry: String, data: JSONObject, edit: Boolean = false, message: String? = null) {
        name = entry
        file = data
        editor = null
        detail.removeAllViews()
        val binary = data.isNull("text")
        val kind = when {
            binary -> "Binario o texto no UTF-8"
            data.getBoolean("partial") -> "Vista parcial · 64 KiB"
            else -> "UTF-8"
        }
        detail.addView(label(name, 19).apply {
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.MIDDLE
        })
        detail.addView(label("${size(data.getLong("size"))}   ·   $kind", 13, colors.muted))
        detail.gap(12)
        if (edit) {
            editor = EditText(this).apply {
                background = keycap(colors.panel, dp(10))
                setPadding(dp(12), dp(12), dp(12), dp(12))
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                    InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                typeface = look.typeface(this@FilesActivity)
                setTextColor(colors.text)
                textSize = look.size.toFloat()
                gravity = Gravity.TOP or Gravity.START
                setText(data.getString("text"))
                setSelection(text.length)
                isSaveEnabled = false
                contentDescription = "Editor de texto"
            }
            detail.addView(editor, fill())
            editor?.requestFocus()
        } else {
            val content = if (binary) "Vista previa no disponible. Puedes exportar el archivo completo."
                else data.getString("text").ifEmpty { "Archivo vacío" }
            detail.addView(ScrollView(this).apply {
                preferSmoothMotion()
                background = keycap(colors.panel, dp(10))
                addView(label(content, look.size, if (binary) colors.muted else colors.text).apply {
                    setPadding(dp(14), dp(14), dp(14), dp(14))
                    typeface = look.typeface(this@FilesActivity)
                    setLineSpacing(0f, 1.2f)
                    setTextIsSelectable(!binary)
                })
            }, fill())
        }
        detail.gap()
        val actions = row()
        detail.addView(actions)
        if (edit) {
            actions.addView(key("Guardar", true) { save(name, false) }, grow())
            actions.gap()
            actions.addView(key("Copia") { askName("Guardar copia", "") { save(it, true) } })
            actions.gap()
            actions.addView(key("Cancelar") { back() })
        } else {
            if (data.getBoolean("editable")) {
                actions.addView(key("Editar", true) { showFile(entry, data, true) }, grow())
                actions.gap()
            }
            actions.addView(key("Exportar", binary) { pick(true) }, grow())
        }
        refreshLayout()
        notify(message ?: if (edit) "Edición local · máximo 64 KiB" else path.text.toString())
    }

    private fun askName(title: String, default: String, submit: (String) -> Unit) {
        val field = EditText(this).apply {
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            hint = "Nombre local"
            setText(default)
            selectAll()
            isSaveEnabled = false
        }
        val dialog = AlertDialog.Builder(this).setTitle(title)
            .setView(FrameLayout(this).apply { setPadding(dp(20), 0, dp(20), 0); addView(field) })
            .setPositiveButton("Aceptar", null).setNegativeButton("Cancelar", null).show()
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val entry = field.text.toString()
            if (entry.isBlank() || entry.contains('/') || entry.contains('\\') || entry in listOf(".", "..")) {
                field.error = "Escribe un nombre sin rutas"
            } else {
                dialog.dismiss()
                submit(entry)
            }
        }
        field.requestFocus()
    }
    private fun create() {
        AlertDialog.Builder(this).setTitle("Nuevo").setItems(arrayOf("Archivo de texto", "Carpeta")) { _, i ->
            askName(if (i == 0) "Nuevo archivo" else "Nueva carpeta", "") { entry ->
                val query = request(if (i == 0) "save" else "mkdir", entry)
                work({ call(query) }) { result ->
                    if (entry.startsWith('.')) hidden = true
                    if (i == 0) {
                        updateEntry(entry, result)
                        showFile(entry, result, true)
                    } else load(folder, "Carpeta creada")
                }
            }
        }.show()
    }
    private fun updateEntry(entry: String, result: JSONObject) {
        val item = JSONObject().put("name", entry).put("size", result.getLong("size")).put("folder", false)
        items = if (items.none { it.getString("name") == entry }) listOf(item) + items
            else items.map { if (it.getString("name") == entry) item else it }
    }
    private fun save(entry: String, copy: Boolean) {
        val field = editor ?: return
        val original = file ?: return
        val text = field.text.toString()
        val query = request("save", entry).put("content", text)
        if (!copy) query.put("version", original.getString("version"))
        field.isEnabled = false
        work({ call(query) }, { field.isEnabled = true }) {
            hideIme()
            updateEntry(entry, it)
            showFile(entry, it, message = "Guardado · $entry")
        }
    }
    private fun hideIme() {
        getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(window.decorView.windowToken, 0)
    }
    @Suppress("DEPRECATION")
    private fun pick(export: Boolean) {
        val intent = Intent(if (export) Intent.ACTION_CREATE_DOCUMENT else Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType(if (export) "application/octet-stream" else "*/*")
        if (export) {
            val snapshot = file ?: return
            exporting = request("export", name).put("version", snapshot.getString("version"))
            intent.putExtra(Intent.EXTRA_TITLE, name)
        }
        runCatching { startActivityForResult(intent, if (export) EXPORT else IMPORT) }.onFailure {
            exporting = null
            notify("No se encontró un selector de documentos", true)
        }
    }
    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putString("folder", folder)
        out.putBoolean("hidden", hidden)
        out.putString("export", exporting?.toString())
    }
    @Deprecated("Activity result callback")
    override fun onActivityResult(code: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(code, resultCode, data)
        val query = exporting
        exporting = null
        val uri = data?.data
        if (resultCode != RESULT_OK || uri == null) {
            notify("Selección cancelada")
            return
        }
        if (busy || uri.scheme != "content") {
            notify("Vuelve a seleccionar el documento", true)
            return
        }
        if (code == EXPORT && query != null) {
            copyDocument(uri, query, true)
        } else if (code == IMPORT) {
            work({
                contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) it.getString(0) else null }
                    ?.takeIf { it.length <= 255 && !it.contains('/') && !it.contains('\\') }
                    ?: "documento"
            }) { default ->
                askName("Importar copia", default) { entry ->
                    copyDocument(uri, request("import", entry), false)
                }
            }
        }
    }
    private fun copyDocument(uri: Uri, query: JSONObject, export: Boolean) {
        val entry = query.getString("name")
        val job = FileTransfer { n ->
            main.post { if (transfer != null) notify("Copiando · ${size(n)}") }
        }
        transfer = job
        stop.visibility = View.VISIBLE
        work({
            val descriptor = contentResolver.openFileDescriptor(uri, if (export) "rw" else "r", job.signal)
                ?: throw IOException("Documento no disponible")
            descriptor.use {
                if (!export) job.source = it
                call(query, it, job)
            }
        }) {
            val length = size(it.getLong("size"))
            if (export) notify("Exportado · $length")
            else {
                if (entry.startsWith('.')) hidden = true
                load(folder, "Importado · $entry · $length")
            }
        }
    }
    private fun back() {
        if (busy) {
            transfer?.signal?.cancel()
            return
        }
        val data = file
        if (data != null && editor != null) {
            fun closeEdit() { hideIme(); showFile(name, data) }
            if (editor?.text.toString() == data.getString("text")) closeEdit()
            else AlertDialog.Builder(this).setTitle("¿Descartar cambios?")
                .setMessage("El original permanecerá intacto.")
                .setNegativeButton("Seguir editando", null)
                .setPositiveButton("Descartar") { _, _ -> closeEdit() }.show()
        } else if (data != null && !wide) empty()
        else if (folder.isNotEmpty()) up()
        else finish()
    }
    @Deprecated("Hardware back and Android gesture")
    override fun onBackPressed() = back()
    override fun onDestroy() {
        transfer?.signal?.cancel()
        worker.shutdownNow()
        super.onDestroy()
    }
    private companion object {
        const val IMPORT = 831
        const val EXPORT = 832
    }
}
