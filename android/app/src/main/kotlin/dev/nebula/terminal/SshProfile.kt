package dev.nebula.terminal

import android.content.Context
import android.os.ParcelFileDescriptor
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import com.jcraft.jsch.ChannelShell
import com.jcraft.jsch.Session
import org.json.JSONObject
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.util.UUID

internal data class SshProfile(val id: String, val name: String, val endpoint: Endpoint, val pin: String) {
    init {
        require(UUID.fromString(id).toString() == id)
        require(name.matches(Regex("[\\p{L}\\p{N}][\\p{L}\\p{N} _.\\-]{0,31}"))) { "Nombre de perfil no válido" }
        require(pin.matches(Regex("SHA256:[A-Za-z0-9+/]{43}")))
    }
    val alias get() = "dev.nebula.ssh.$id"
    val address get() = endpoint.user + "@" + endpoint.hostId
    fun encode() = JSONObject().put("name", name).put("user", endpoint.user)
        .put("host", endpoint.host).put("port", endpoint.port).put("pin", pin).toString()
    fun identity(): SshIdentity {
        val store = keys()
        val key = store.getKey(alias, null) as? PrivateKey ?: error("Clave no disponible. Vuelve a crear el perfil.")
        check(key.encoded == null)
        return SshIdentity(store.getCertificate(alias).publicKey as ECPublicKey, key)
    }
    fun connect() = openSsh(endpoint, pin, identity())
    companion object {
        fun keys() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    }
}

/** Private profile metadata. The Keystore alias, never a private key, is persisted. */
internal class SshProfiles(context: Context) {
    private val storage = context.getSharedPreferences("ssh-profiles-v1", Context.MODE_PRIVATE)
    fun list() = storage.all.map { (id, entry) ->
        val obj = JSONObject(entry as String)
        SshProfile(id, obj.getString("name"),
            Endpoint(obj.getString("host"), obj.getInt("port"), obj.getString("user")), obj.getString("pin"))
    }.sortedBy { it.name }

    fun create(profile: SshProfile) {
        val profiles = list()
        require(profiles.size < 32) { "Límite de 32 perfiles" }
        require(profiles.none { it.name.equals(profile.name, true) || it.endpoint == profile.endpoint }) {
            "Ya existe ese nombre o cuenta"
        }
        require(profiles.none { it.endpoint.hostId == profile.endpoint.hostId && it.pin != profile.pin }) {
            "La huella no coincide con otro perfil de este servidor"
        }
        val store = SshProfile.keys()
        check(!store.containsAlias(profile.alias))
        val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
        generator.initialize(KeyGenParameterSpec.Builder(profile.alias, KeyProperties.PURPOSE_SIGN)
            .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
            .setDigests(KeyProperties.DIGEST_SHA256).build())
        generator.generateKeyPair()
        try {
            profile.identity()
            check(storage.edit().putString(profile.id, profile.encode()).commit())
        } catch (e: Exception) {
            store.deleteEntry(profile.alias)
            throw e
        }
    }
    fun remove(profile: SshProfile) {
        SshProfile.keys().deleteEntry(profile.alias)
        check(storage.edit().remove(profile.id).commit())
    }
}

/** Dedicated SSH channel per tab. No shell process or shell startup commands on this path. */
internal class RemotePty(private val session: Session) : AutoCloseable {
    private var channel: ChannelShell? = null
    private var width = 0
    private var height = 0

    fun start(bridge: NativeBridge, rows: Int, cols: Int) {
        val shell = session.openChannel("shell") as ChannelShell
        channel = shell
        val sockets = ParcelFileDescriptor.createSocketPair()
        sockets[0].use { local ->
            val peer = sockets[1]
            try {
                bridge.remote(local.fd, rows, cols)
                shell.setOutputStream(ParcelFileDescriptor.AutoCloseOutputStream(peer))
                val input = ParcelFileDescriptor.dup(peer.fileDescriptor)
                shell.setInputStream(ParcelFileDescriptor.AutoCloseInputStream(input))
                shell.setPtyType("xterm-256color", cols, rows, 0, 0)
                height = rows
                width = cols
                shell.connect(12000)
            } catch (e: Exception) {
                peer.close()
                throw e
            }
        }
    }
    fun resize(rows: Int, cols: Int) {
        if (height == rows && width == cols) return
        channel?.setPtySize(cols, rows, 0, 0)
        height = rows
        width = cols
    }
    override fun close() {
        try { channel?.disconnect() } finally { session.disconnect() }
    }
}

internal fun sshError(e: Throwable) = when (e) {
    is HostRejected -> "Bloqueado · la huella SSH cambió. Verifica con tu equipo."
    is com.jcraft.jsch.JSchException -> if (e.message?.contains("Auth fail") == true)
        "Acceso denegado. Autoriza la clave pública en el servidor."
        else "Conexión SSH fallida. Revisa la red, el puerto y los algoritmos."
    is IllegalArgumentException, is IllegalStateException -> e.message?.take(140) ?: "Datos no válidos"
    is java.security.GeneralSecurityException -> "Clave no disponible en Android Keystore"
    else -> "Conexión interrumpida. Revisa la red y vuelve a conectar."
}
