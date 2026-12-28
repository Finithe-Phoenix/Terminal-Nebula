package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.text.InputType
import android.text.format.Formatter
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject
import java.nio.CharBuffer
import java.util.concurrent.Executors

class BackupActivity : Activity() {
    private val colors by lazy { Appearance.read(this).palette }
    private val bridge by lazy { NativeBridge() }
    private val main = Handler(Looper.getMainLooper())
    private lateinit var body: LinearLayout
    private lateinit var scroll: ScrollView
    private var pass = ByteArray(0)
    private var pending: JSONObject? = null
    private var busy = false
    private var rootPage = true
    private val home get() = filesDir.canonicalPath
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            isFocusableInTouchMode = true
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        }
        scroll = ScrollView(this).apply {
            preferSmoothMotion()
            setBackgroundColor(colors.background)
            setOnApplyWindowInsetsListener { view, insets ->
                val x = maxOf(dp(18), (resources.displayMetrics.widthPixels - dp(580)) / 2)
                @Suppress("DEPRECATION")
                view.setPadding(x + insets.systemWindowInsetLeft, dp(18) + insets.systemWindowInsetTop,
                    x + insets.systemWindowInsetRight, dp(24) + insets.systemWindowInsetBottom)
                insets
            }
            addView(body)
        }
        setContentView(scroll)
        menu()
    }

    private fun line(s: String, size: Int = 15, color: Int = colors.muted) = TextView(this).also {
        it.text = s
        it.textSize = size.toFloat()
        it.setTextColor(color)
        it.setPadding(0, dp(6), 0, dp(6))
        if (size > 18) it.setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        body.addView(it)
    }
    private fun page(title: String) {
        getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(body.windowToken, 0)
        rootPage = false
        body.removeAllViews()
        body.requestFocus()
        scroll.scrollTo(0, 0)
        line("NEBULA    /    COPIAS", 13, colors.accent).letterSpacing = .12f
        line(title, 25, colors.text)
    }
    private fun action(text: String, primary: Boolean = false, click: () -> Unit) {
        val button = TextView(this).apply {
            this.text = text
            textSize = 16f
            gravity = Gravity.CENTER
            isFocusable = true
            minHeight = dp(50)
            setPadding(dp(8), dp(8), dp(8), dp(8))
            setTextColor(if (primary) colors.background else colors.text)
            background = keycap(if (primary) colors.accent else colors.panel, dp(12))
            setOnClickListener { if (!busy) click() }
        }
        body.addView(button, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
    }
    private fun check(label: String) = CheckBox(this).also {
        it.text = label
        it.minHeight = dp(48)
        it.setTextColor(colors.text)
        body.addView(it)
    }
    private fun field(label: String, secret: Boolean = true) = EditText(this).also {
        it.contentDescription = label
        it.hint = label
        it.setHintTextColor(colors.muted)
        it.setTextColor(colors.text)
        it.isSingleLine = true
        it.minHeight = dp(54)
        it.isSaveEnabled = false
        it.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or
            if (secret) InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
        it.imeOptions = EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING or EditorInfo.IME_FLAG_NO_EXTRACT_UI
        it.filters = arrayOf(InputFilter.LengthFilter(if (secret) 512 else 40))
        body.addView(it)
    }
    @Synchronized private fun wipe() {
        pass.fill(0)
        pass = ByteArray(0)
        pending = null
    }
    private fun failure(message: String) {
        wipe()
        page("Operación interrumpida")
        line(message, 16, colors.danger)
        line("Conserva el original. Una exportación interrumpida puede dejar un documento incompleto.")
        action("Volver a copias", true) { menu() }
    }
    private fun <T> work(label: String, run: () -> T, done: (T) -> Unit) {
        if (busy) return
        busy = true
        page(label)
        body.addView(ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply { isIndeterminate = true })
        line("Mantén Nebula abierta hasta que termine.")
        worker.execute {
            val outcome = runCatching(run)
            main.post {
                if (isFinishing || isDestroyed) return@post
                busy = false
                runCatching { done(outcome.getOrThrow()) }.onFailure {
                    failure(when (it) {
                        is SecurityException -> "Permiso revocado. Selecciona el archivo otra vez."
                        is java.io.IOException -> it.message?.take(200) ?: "Error de lectura o escritura"
                        else -> "No se pudo procesar la copia o sus preferencias."
                    })
                }
            }
        }
    }

    private fun menu() {
        wipe()
        page("Copias cifradas")
        rootPage = true
        line("Conserva archivos, paneles y apariencia fuera de la app. Usa una contraseña que puedas recuperar después de reinstalar.")
        action("Crear copia", true) { sources() }
        action("Restaurar copia") { pick(null) }
        action("Volver a la terminal") { finish() }
        line("Sin claves, historial ni comandos de arranque. Revisa los archivos antes de compartirlos.", 14)
    }
    private fun sources() {
        work("Leyendo proyectos", { JSONArray(bridge.workspace(home, "list", "", "")) }) { names ->
            page("Elige el contenido")
            line("Se incluyen las carpetas de los paneles seleccionados. Si uno usa ~, se examina toda la carpeta personal.")
            line("Se omiten archivos ocultos, .git, enlaces y nombres sensibles. Los archivos visibles pueden contener secretos.", 14, colors.accent)
            val hosts = check("Incluir direcciones y usuarios SSH como borradores")
            fun scan(name: String) {
                val include = hosts.isChecked
                val request = JSONObject().put("action", "scan").put("name", name)
                work("Revisando archivos", {
                    request.put("settings", PortableSettings.fromApp(this, include).encode())
                    JSONObject(bridge.backup(home, request.toString(), ByteArray(0), -1))
                }) { review(it, null, request) }
            }
            for (i in 0 until names.length()) {
                val name = names.getString(i)
                action(name, i == 0) { scan(name) }
            }
            action("Carpeta personal completa", names.length() == 0) { scan("") }
            action("Cancelar") { menu() }
        }
    }
    private fun review(info: JSONObject, uri: Uri?, source: JSONObject?) {
        val settings = PortableSettings.read(info.getJSONObject("settings"))
        val name = info.getString("name")
        page(if (uri == null) "Revisar exportación" else "Revisar restauración")
        val total = Formatter.formatFileSize(this, info.getLong("bytes"))
        val panes = info.getJSONArray("panes")
        line(name, 21, colors.text)
        line("${info.getInt("files")} archivos   ·   $total   ·   ${panes.length()} paneles", 16, colors.good)
        for (i in 0 until panes.length()) {
            val panel = panes.getJSONObject(i)
            line("${panel.getString("title")}   ·   ${panel.getString("dir")}", 14)
        }
        val paths = info.getJSONArray("paths")
        action("Ver lista de archivos") {
            val items = Array(paths.length()) { paths.getString(it) }
            AlertDialog.Builder(this).setTitle("Archivos y carpetas")
                .setItems(items, null).setPositiveButton("Cerrar", null).create().apply {
                    window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                    show()
                }
        }
        line("Entradas omitidas al crear la copia · ${info.getLong("omitted")}", 14)
        val look = settings.look
        line("Apariencia · ${look.palette.title} · ${look.size} sp · ${look.spacing}%")
        for (host in settings.drafts) line("SSH · ${host.name} · ${host.endpoint.user}@${host.endpoint.hostId}", 14)
        val hash = info.getString("reviewed")
        if (uri == null) {
            line("Comprueba que el contenido no incluya datos privados. Los filtros por nombre no inspeccionan el texto.", 14, colors.accent)
            action("Definir contraseña", true) {
                pending = requireNotNull(source).put("action", "seal").put("reviewed", hash)
                password(null)
            }
        } else {
            line("Se creará ~/Copia-NOMBRE. Para evitar conflictos puedes cambiar el nombre. Los procesos no se reinician.")
            val field = field("Nombre del proyecto", false).apply { setText(name); selectAll() }
            val applyLook = check("Aplicar la apariencia de la copia")
            val applyHosts = if (settings.drafts.isEmpty()) null else check("Añadir borradores SSH sin confianza ni claves")
            action("Restaurar proyecto", true) {
                val dest = field.text.toString().trim()
                val useLook = applyLook.isChecked
                val useHosts = applyHosts?.isChecked == true
                val args = JSONObject().put("action", "restore").put("reviewed", hash).put("name", dest)
                work("Restaurando en una carpeta nueva", {
                    val result = call(uri, args, false)
                    val missed = useHosts && !HostDraft.merge(this, settings.drafts)
                    if (useLook) look.save(this)
                    result.getString("directory") to missed
                }) { (dir, missed) ->
                    wipe()
                    page("Proyecto restaurado")
                    line("~/$dir", 18, colors.good)
                    line("Desde Paneles → Proyectos abre $dest. Los comandos previos se han omitido.")
                    if (missed) line("Los borradores SSH no caben. Conserva la copia.", 15, colors.danger)
                    action("Volver a la terminal", true) { finish() }
                }
            }
        }
        action("Cancelar") { menu() }
    }

    private fun bytes(field: EditText): ByteArray {
        val encoded = Charsets.UTF_8.newEncoder().encode(CharBuffer.wrap(field.text))
        val value = ByteArray(encoded.remaining())
        encoded.get(value)
        if (encoded.hasArray()) encoded.array().fill(0)
        field.text.clear()
        return value
    }

    private fun password(uri: Uri?) {
        page(if (uri == null) "Proteger la copia" else "Abrir copia")
        if (uri == null) line("Usa una frase única de al menos 12 caracteres. Guárdala fuera de Nebula. Sin ella no podrás restaurar.")
        val first = field("Contraseña")
        val repeat = if (uri == null) field("Repetir contraseña") else null
        val error = line("", 14, colors.danger)
        action(if (uri == null) "Elegir destino" else "Verificar copia", true) {
            if (first.text.isBlank() || first.text.contains('\u0000') ||
                (repeat != null && Character.codePointCount(first.text, 0, first.text.length) < 12)) {
                error.text = "Escribe una contraseña válida"
                return@action
            }
            val secret = runCatching { bytes(first) }.getOrNull() ?: run {
                error.text = "La contraseña contiene texto no válido"
                return@action
            }
            if (repeat != null) {
                val again = runCatching { bytes(repeat) }.getOrElse { ByteArray(0) }
                val same = java.security.MessageDigest.isEqual(secret, again)
                again.fill(0)
                if (!same) {
                    secret.fill(0)
                    error.text = "Las contraseñas no coinciden"
                    return@action
                }
            }
            pass = secret
            if (uri == null) pick("Nebula-${pending?.optString("name")?.ifEmpty { "Personal" }}.age")
            else work("Verificando la copia", { call(uri, JSONObject().put("action","preview"), false) }) {
                review(it, uri, null)
            }
        }
        action("Cancelar") { menu() }
    }

    @Suppress("DEPRECATION")
    private fun pick(title: String?) {
        val intent = Intent(if (title == null) Intent.ACTION_OPEN_DOCUMENT else Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType(if (title == null) "*/*" else "application/octet-stream")
        if (title != null) intent.putExtra(Intent.EXTRA_TITLE, title)
        runCatching { startActivityForResult(intent, if (title == null) 810 else 811) }
            .onFailure { failure("No se encontró el selector de documentos") }
    }

    private fun call(uri: Uri, args: JSONObject, write: Boolean): JSONObject {
        val doc = contentResolver.openFileDescriptor(uri, if (write) "rw" else "r")
            ?: throw java.io.IOException("Documento no disponible")
        return doc.use {
            // Activity destruction may wipe the UI copy while a provider is opening.
            val key = synchronized(this) { pass.copyOf() }
            try {
                check(key.isNotEmpty())
                val data = JSONObject(bridge.backup(home, args.toString(), key, it.fd))
                it.checkError()
                data
            } finally { key.fill(0) }
        }
    }

    @Deprecated("Selector de documentos del sistema")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        super.onActivityResult(code, result, data)
        val uri = data?.data
        if (result != RESULT_OK || uri == null || uri.scheme != "content") { menu(); return }
        if (code == 810) { password(uri); return }
        val args = pending ?: return failure("Vuelve a iniciar la copia")
        work("Cifrando y comprobando el destino", {
            val written = call(uri, args, true)
            val checked = call(uri, JSONObject().put("action","preview"), false)
            require(written.getString("reviewed") == checked.getString("reviewed"))
        }) {
            wipe()
            page("Copia verificada")
            line("El documento externo se abrió con la contraseña y coincide con el contenido revisado.", 16, colors.good)
            line("Conserva el archivo y la contraseña por separado. Verifica la restauración antes de desinstalar.")
            action("Volver a la terminal", true) { finish() }
        }
    }

    @Deprecated("Android back")
    override fun onBackPressed() {
        if (!busy) { if (rootPage) finish() else menu() }
    }
    override fun onDestroy() {
        wipe()
        super.onDestroy()
    }
    private companion object { val worker = Executors.newSingleThreadExecutor() }
}
