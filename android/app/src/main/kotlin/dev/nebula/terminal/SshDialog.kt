package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import com.jcraft.jsch.SftpException
import java.util.UUID
import java.util.concurrent.Executors

internal class SshDialog(private val app: Activity, private val open: (SshProfile) -> Unit) {
    private val profiles = SshProfiles(app)
    private val main = Handler(Looper.getMainLooper())
    private var dialog: AlertDialog? = null
    private var cancel: (() -> Unit)? = null
    private var ticket = 0
    private val colors get() = Appearance.read(app).palette
    private fun dp(n: Int) = (app.resources.displayMetrics.density * n).toInt()

    fun dismiss() {
        ticket++
        cancel?.invoke()
        cancel = null
        dialog?.dismiss()
        dialog = null
    }

    private fun page(title: String, allowCancel: Boolean = true,
                     build: LinearLayout.() -> Unit) {
        dialog?.dismiss()
        val body = LinearLayout(app).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(16), dp(20), dp(18))
            setBackgroundColor(colors.background)
            line(title, 20, colors.text)
            build()
        }
        val view = AlertDialog.Builder(app).setView(ScrollView(app).apply { preferSmoothMotion(); addView(body) })
            .setCancelable(allowCancel).create()
        view.setOnCancelListener { dismiss() }
        dialog = view
        view.show()
        view.window?.setLayout(minOf(dp(512), app.resources.displayMetrics.widthPixels - dp(12)), -2)
        @Suppress("DEPRECATION")
        view.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
    }
    private fun LinearLayout.line(value: String, sp: Int = 14, color: Int = colors.muted) =
        TextView(app).also {
            it.text = value
            it.textSize = sp.toFloat()
            it.setTextColor(color)
            it.setPadding(0, dp(4), 0, dp(6))
            if (sp >= 20) it.setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            addView(it)
        }
    private fun LinearLayout.action(value: String, primary: Boolean = false, run: () -> Unit) {
        addView(TextView(app).apply {
            text = value
            textSize = 15f
            gravity = Gravity.CENTER
            minHeight = dp(48)
            isFocusable = true
            setTextColor(if (primary) colors.background else colors.text)
            background = keycap(if (primary) colors.accent else colors.panel, dp(10))
            setOnClickListener { run() }
        }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
    }
    private fun LinearLayout.field(label: String, value: String = "", number: Boolean = false) =
        EditText(app).also {
            it.hint = label
            it.contentDescription = label
            it.setHintTextColor(colors.muted)
            it.setTextColor(colors.text)
            it.textSize = 16f
            it.isSingleLine = true
            it.inputType = if (number) InputType.TYPE_CLASS_NUMBER else
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            it.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            it.isSaveEnabled = false
            it.setText(value)
            it.minHeight = dp(48)
            addView(it)
        }

    private fun <T> work(label: String, transfer: Boolean = false, operation: (FileTransfer) -> T, done: (T) -> Unit) {
        val token = ++ticket
        lateinit var status: TextView
        val job = FileTransfer { n -> main.post {
            if (ticket == token) status.text = "Procesando · ${n / 1024} KiB"
        } }
        cancel = { job.signal.cancel() }
        page(label, false) {
            status = line("Un momento…")
            if (transfer) action("Cancelar") {
                job.signal.cancel()
                status.text = "Cancelando…"
            }
        }
        worker.execute {
            val result = runCatching { operation(job) }
            main.post {
                if (ticket != token || app.isFinishing || app.isDestroyed) return@post
                cancel = null
                runCatching { done(result.getOrThrow()) }.onFailure { error ->
                    val msg = when {
                        job.signal.isCanceled -> "Copia cancelada. Comprueba el destino."
                        error is SftpException -> "Revisa la ruta y los permisos del servidor."
                        error is java.io.IOException && transfer -> error.message?.take(120) ?: "Error de copia"
                        else -> sshError(error)
                    }
                    page("Operación interrumpida") {
                        line(msg, 15, colors.danger)
                        action("Volver a perfiles", true) { list() }
                        action("Cerrar") { dismiss() }
                    }
                }
            }
        }
    }

    fun list(): Unit = work("SSH y SFTP", operation = { profiles.list() }) { entries ->
        page("SSH y SFTP") {
            line("Conexiones con clave de Android Keystore")
            action("Nuevo perfil", true) { create() }
            for (entry in entries) action(entry.name + "   ·   " + entry.address) { review(entry) }
            for (draft in HostDraft.list(app)) {
                action("Borrador · " + draft.name) { create(draft) }
            }
            action("Cerrar") { dismiss() }
        }
    }

    private fun create(draft: HostDraft? = null) {
        page("Nuevo perfil SSH") {
            if (draft != null) line("Perfil recuperado. Verifica el servidor y autoriza una clave nueva.")
            val label = field("Nombre del perfil", draft?.name.orEmpty())
            val host = field("Servidor o IP", draft?.endpoint?.host.orEmpty())
            val user = field("Usuario", draft?.endpoint?.user.orEmpty())
            val port = field("Puerto", draft?.endpoint?.port?.toString() ?: "22", true)
            action("Ver huella", true) {
                val name = label.text.toString().trim()
                val endpoint = try {
                    Endpoint(host.text.toString().trim().lowercase(), port.text.toString().toIntOrNull() ?: 0,
                        user.text.toString().trim())
                } catch (e: IllegalArgumentException) {
                    Toast.makeText(app, e.message, Toast.LENGTH_LONG).show()
                    return@action
                }
                work("Comprobando servidor", operation = {
                    val known = profiles.list().firstOrNull { it.endpoint.hostId == endpoint.hostId }
                    val pin = try {
                        openSsh(endpoint, null, null).disconnect()
                        error("Sin verificación")
                    } catch (e: HostRejected) { e.fingerprint }
                    if (known != null && pin != known.pin) throw HostRejected(pin, true)
                    SshProfile(UUID.randomUUID().toString(), name, endpoint, pin)
                }) { profile ->
                    page("Verificar servidor") {
                        line(profile.address, 16, colors.text)
                        line("Compara la huella con la que te dio tu equipo por otro canal. Si no coincide, cancela.")
                        line(profile.pin, 15, colors.accent).typeface = Typeface.MONOSPACE
                        action("Confirmar huella", true) {
                            work("Creando clave", operation = {
                                profiles.create(profile)
                                if (draft != null) HostDraft.merge(app, emptyList(), draft)
                            }) { review(profile) }
                        }
                        action("Cancelar") { dismiss() }
                    }
                }
            }
            if (draft != null) action("Descartar borrador") {
                work("Descartando", operation = { check(HostDraft.merge(app, emptyList(), draft)) }) { list() }
            }
            action("Cancelar") { dismiss() }
        }
    }

    private fun review(profile: SshProfile) {
        page(profile.name) {
            line(profile.address, 16, colors.text)
            line(profile.pin, 13, colors.accent).typeface = Typeface.MONOSPACE
            line("Autoriza la clave pública en el servidor antes de conectar.")
            action("Abrir terminal SSH", true) { dismiss(); open(profile) }
            action("Clave pública") {
                work("Leyendo clave", operation = { profile.identity().authorizedKey() }) { key ->
                    page("Clave pública") {
                        line("Tu equipo puede añadir esta línea a ~/.ssh/authorized_keys del servidor.")
                        line(key, 13, colors.text).typeface = Typeface.MONOSPACE
                        action("Copiar clave pública", true) {
                            app.getSystemService(ClipboardManager::class.java)
                                .setPrimaryClip(ClipData.newPlainText("SSH", key))
                            review(profile)
                        }
                        action("Volver") { review(profile) }
                    }
                }
            }
            action("Enviar por SFTP") { copy(profile, true) }
            action("Recibir por SFTP") { copy(profile, false) }
            action("Eliminar perfil") {
                page("¿Eliminar ${profile.name}?") {
                    line("Se perderá la clave de este perfil. Las sesiones abiertas continuarán. Retira la clave pública del servidor.")
                    action("Eliminar perfil y clave") {
                        work("Eliminando", operation = { profiles.remove(profile) }) { list() }
                    }
                    action("Cancelar", true) { review(profile) }
                }
            }
            action("Volver a perfiles") { list() }
        }
    }

    private fun copy(profile: SshProfile, upload: Boolean) {
        page(if (upload) "Enviar por SFTP" else "Recibir por SFTP") {
            line(profile.address, 16, colors.text)
            line("Escribe las rutas completas con nombre de archivo. La ruta local parte de ~. El destino debe ser nuevo.")
            val local = field(if (upload) "Origen local" else "Destino local")
            val remote = field(if (upload) "Destino remoto" else "Origen remoto")
            action(if (upload) "Enviar archivo" else "Recibir archivo", true) {
                val path = local.text.toString()
                val target = remote.text.toString()
                work("Transferencia SFTP", true, {
                    SftpCopy(app, it).run(profile, upload, path, target)
                }) { result ->
                    page("Copia verificada") {
                        line(result, 14, colors.good).typeface = Typeface.MONOSPACE
                        action("Volver al perfil", true) { review(profile) }
                        action("Cerrar") { dismiss() }
                    }
                }
            }
            action("Cancelar") { review(profile) }
        }
    }
    private companion object { val worker = Executors.newSingleThreadExecutor() }
}
