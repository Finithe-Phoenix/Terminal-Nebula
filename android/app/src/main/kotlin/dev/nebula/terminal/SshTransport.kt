package dev.nebula.terminal

import com.jcraft.jsch.*
import com.jcraft.jsch.asn1.ASN1
import java.math.BigInteger
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.util.Base64

private const val ALG = "ecdsa-sha2-nistp256"
private fun fields(vararg values: ByteArray) =
    ByteBuffer.allocate(values.sumOf { 4 + it.size }).apply {
        for (v in values) putInt(v.size).put(v)
    }.array()

/** Only JCA receives the private key handle. Never export its encoding. */
internal class SshIdentity(key: ECPublicKey, private val signingKey: PrivateKey) : Identity {
    private fun coord(n: BigInteger): ByteArray {
        require(n.signum() >= 0 && n.bitLength() <= 256)
        val bytes = n.toByteArray()
        return (ByteArray(32) + bytes).copyOfRange(bytes.size, bytes.size + 32)
    }
    private val blob = fields(ALG.toByteArray(), "nistp256".toByteArray(),
        byteArrayOf(4) + coord(key.w.affineX) + coord(key.w.affineY))

    fun authorizedKey(): String = ALG + " " + Base64.getEncoder().encodeToString(blob)
    override fun getPublicKeyBlob() = blob.clone()
    override fun getName() = "Nebula"
    override fun getAlgName() = ALG
    override fun isEncrypted() = false
    override fun setPassphrase(passphrase: ByteArray?) = false
    override fun clear() = Unit
    override fun getSignature(data: ByteArray, alg: String): ByteArray {
        require(alg == ALG)
        return getSignature(data)
    }
    override fun getSignature(data: ByteArray): ByteArray {
        val signature = Signature.getInstance("SHA256withECDSA").run {
            initSign(signingKey)
            update(data)
            ASN1(sign())
        }
        // SSH encodes the two positive DER integers as length-prefixed mpints.
        val values = signature.contents
        check(signature.isSEQUENCE && values.size == 2 && values.all { it.isINTEGER })
        return fields(ALG.toByteArray(), fields(values[0].content, values[1].content))
    }
}

internal data class Endpoint(val host: String, val port: Int, val user: String) {
    init {
        require(host.length in 1..253 && host.matches(Regex("[A-Za-z0-9.:_-]+")) &&
            host.first() !in "-." && !host.endsWith('.')) { "Escribe un host o una IP sin esquema" }
        require(port in 1..65535) { "Puerto no válido" }
        require(user.matches(Regex("[A-Za-z0-9_][A-Za-z0-9_@.-]{0,63}"))) { "Usuario no válido" }
    }
    val hostId get() = if (port == 22) host else "[$host]:$port"
}

internal class HostRejected(val fingerprint: String, val changed: Boolean) :
    Exception(if (changed) "La huella del servidor ha cambiado" else "Comprueba la huella del servidor")

private class PinnedHost(val endpoint: Endpoint, val pin: String?) : HostKeyRepository {
    var rejection: HostRejected? = null
    override fun check(host: String, key: ByteArray): Int {
        require(host == endpoint.hostId)
        val digest = MessageDigest.getInstance("SHA-256").digest(key)
        val actual = "SHA256:" + Base64.getEncoder().withoutPadding().encodeToString(digest)
        if (actual == pin) return HostKeyRepository.OK
        rejection = HostRejected(actual, pin != null)
        return if (pin == null) HostKeyRepository.NOT_INCLUDED else HostKeyRepository.CHANGED
    }
    override fun getHostKey() = emptyArray<HostKey>()
    override fun getHostKey(host: String?, type: String?) = emptyArray<HostKey>()
    override fun getKnownHostsRepositoryID() = "Nebula"
    override fun add(hostkey: HostKey?, ui: UserInfo?) = error("Solo lectura")
    override fun remove(host: String?, type: String?) = error("Solo lectura")
    override fun remove(host: String?, type: String?, key: ByteArray?) = error("Solo lectura")
}

/** Probe untrusted hosts with no client identity. Pin approval belongs to the caller. */
internal fun openSsh(endpoint: Endpoint, pin: String?, key: SshIdentity?): Session {
    require((pin == null) == (key == null))
    val client = JSch()
    val guard = PinnedHost(endpoint, pin)
    if (key != null) client.addIdentity(key, null)
    val session = client.getSession(endpoint.user, endpoint.host, endpoint.port)
    try {
        session.hostKeyRepository = guard
        session.setConfig("StrictHostKeyChecking", "yes")
        session.setConfig("PreferredAuthentications", "publickey")
        session.setConfig("PubkeyAcceptedAlgorithms", ALG)
        session.setConfig("server_host_key", "$ALG,rsa-sha2-512,rsa-sha2-256")
        session.setConfig("kex", "ecdh-sha2-nistp256,ecdh-sha2-nistp384")
        for (dir in listOf("c2s", "s2c")) {
            session.setConfig("cipher.$dir", "aes256-gcm@openssh.com,aes128-gcm@openssh.com,aes256-ctr,aes128-ctr")
            session.setConfig("mac.$dir", "hmac-sha2-256-etm@openssh.com,hmac-sha2-512-etm@openssh.com")
        }
        session.serverAliveInterval = 10000
        session.serverAliveCountMax = 3
        session.connect(12000)
        check(pin != null && session.isConnected)
        return session
    } catch (e: Exception) {
        session.disconnect()
        throw guard.rejection ?: e
    }
}
