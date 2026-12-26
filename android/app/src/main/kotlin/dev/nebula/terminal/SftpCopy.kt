package dev.nebula.terminal

import android.content.Context
import android.os.ParcelFileDescriptor
import com.jcraft.jsch.ChannelSftp
import com.jcraft.jsch.SftpException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.RandomAccessFile
import java.security.MessageDigest
import java.util.UUID

/** Stage both ways, verify bytes and publish under a new name only. */
internal class SftpCopy(context: Context, private val job: FileTransfer) {
    private val home = context.filesDir.canonicalPath
    private val cache = context.cacheDir
    private val bridge = NativeBridge()

    fun run(profile: SshProfile, upload: Boolean, local: String, path: String): String {
        val localPath = local.removePrefix("~/")
        require(localPath.isNotEmpty() && !localPath.startsWith("/") && !localPath.endsWith("/") &&
            localPath.split('/').none { it in listOf("", ".", "..") }) { "Usa una ruta dentro de ~" }
        require(path.length in 1..2048 && path.none { it.isISOControl() || it in "*?[]\\"
            || Character.getType(it) == Character.FORMAT.toInt() } &&
            path.removePrefix("/").split('/').none { it in listOf("", ".", "..") }) {
            "Indica un archivo remoto sin comodines ni rutas con .."
        }
        val folder = localPath.substringBeforeLast('/', "")
        val name = localPath.substringAfterLast('/')
        val temp = File.createTempFile("ssh-", ".tmp", cache)
        try {
            return RandomAccessFile(temp, "rw").use { file ->
                check(temp.delete()) { "No se pudo preparar la copia" }
                fun localFile(action: String, version: String = ""): JSONObject {
                    val args = JSONObject().put("action", action).put("folder", folder)
                        .put("name", name).put("version", version)
                    file.seek(0)
                    ParcelFileDescriptor.dup(file.fd).use {
                        return JSONObject(bridge.files(home, args.toString(), it.fd, job))
                    }
                }
                if (upload) localFile("export", localFile("preview").getString("version"))
                job.signal.throwIfCanceled()
                val session = profile.connect()
                try {
                    val sftp = session.openChannel("sftp") as ChannelSftp
                    sftp.connect(12000)
                    val remote = if (path.startsWith('/')) path else sftp.pwd().trimEnd('/') + "/" + path
                    require(remote.none { it in "*?[]\\" })
                    val hash = if (upload) sendFile(sftp, remote, file) else {
                        val meta = sftp.lstat(remote)
                        require(meta.isReg && meta.size in 0..LIMIT) { "Usa un archivo remoto normal de hasta 512 MiB" }
                        val digest = receive(sftp.get(remote), meta.size, file)
                        val after = sftp.lstat(remote)
                        check(after.isReg && meta.mTime == after.mTime && after.size == meta.size &&
                            digest.contentEquals(localDigest(file))) { "El archivo cambió durante la descarga" }
                        job.signal.throwIfCanceled()
                        localFile("import")
                        digest
                    }
                    "${file.length()} bytes · SHA-256\n" + hash.joinToString("") { "%02x".format(it) }
                } finally { session.disconnect() }
            }
        } finally { temp.delete() }
    }

    private fun sendFile(sftp: ChannelSftp, path: String, file: RandomAccessFile): ByteArray {
        try {
            sftp.lstat(path)
            error("Ya existe el destino remoto")
        } catch (e: SftpException) {
            if (e.id != ChannelSftp.SSH_FX_NO_SUCH_FILE) throw e
        }
        check(sftp.getExtension("hardlink@openssh.com") == "1") { "El servidor no admite publicación sin reemplazo" }
        val dir = path.substringBeforeLast('/') + "/.neb-" + UUID.randomUUID()
        val tmp = "$dir/data"
        sftp.mkdir(dir)
        try {
            sftp.chmod(448, dir) // 0700
            val digest = MessageDigest.getInstance("SHA-256")
            val buffer = ByteArray(65536)
            file.seek(0)
            sftp.put(tmp).use { out ->
                while (true) {
                    job.signal.throwIfCanceled()
                    val n = file.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    digest.update(buffer, 0, n)
                    job.onBytes(file.filePointer, false)
                }
            }
            sftp.chmod(384, tmp) // 0600
            val remote = receive(sftp.get(tmp), file.length(), null)
            check(digest.digest().contentEquals(remote)) { "No coincide la copia remota" }
            job.signal.throwIfCanceled()
            // OpenSSH's POSIX rename can overwrite a competing writer. Only
            // a successful exclusive link may publish the final name.
            sftp.hardlink(tmp, path)
            return remote
        } finally {
            runCatching { sftp.rm(tmp) }
            runCatching { sftp.rmdir(dir) }
        }
    }

    private fun localDigest(file: RandomAccessFile): ByteArray {
        val digest = MessageDigest.getInstance("SHA-256")
        file.seek(0)
        val buffer = ByteArray(65536)
        while (true) {
            job.signal.throwIfCanceled()
            val n = file.read(buffer)
            if (n < 0) return digest.digest()
            digest.update(buffer, 0, n)
        }
    }

    private fun receive(input: InputStream, size: Long, target: RandomAccessFile?): ByteArray = input.use {
        val buffer = ByteArray(65536)
        val digest = MessageDigest.getInstance("SHA-256")
        var total = 0L
        while (true) {
            job.signal.throwIfCanceled()
            val n = input.read(buffer)
            if (n < 0) break
            total += n
            if (total > size || total > LIMIT) throw IOException("Tamaño remoto inesperado")
            digest.update(buffer, 0, n)
            target?.write(buffer, 0, n)
            job.onBytes(total, false)
        }
        check(total == size) { "Descarga incompleta" }
        digest.digest()
    }

    private companion object { const val LIMIT = 512L * 1024 * 1024 }
}
