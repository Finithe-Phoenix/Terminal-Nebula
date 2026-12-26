package dev.nebula.terminal

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

internal enum class TabMode(val nativeId: Int) {
    NORMAL(0), RECORDED(1), PRIVATE(2)
}

internal data class CommandResult(
    val started: Long, val elapsed: Long, val code: Int, val signal: Int,
    val directory: String, val command: String
) {
    val pending get() = elapsed == -1L
    val detail get() = when {
        pending -> "En curso · resultado desconocido"
        code < 0 -> "Resultado desconocido"
        else -> buildString {
            append("Código ").append(code)
            if (signal > 0) append(" · Señal ").append(signal)
            if (elapsed >= 0) append(" · ").append(elapsed).append(" ms")
        }
    }

    companion object {
        fun parse(event: String): CommandResult {
            val fields = event.split('\u0000', limit = 6)
            return CommandResult(fields[0].toLong(), fields[1].toLong(), fields[2].toInt(),
                fields[3].toInt(), fields[4], fields[5])
        }
    }
}

internal data class Entry(val id: Long, val result: CommandResult, val favorite: Boolean)

/** Access only from the service's serial storage executor. No PTY output column. */
internal class CommandLog(context: Context, name: String = "commands.db") :
    SQLiteOpenHelper(context, name, null, 1, preserveDatabase) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE commands(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started INTEGER NOT NULL,
            elapsed INTEGER NOT NULL,
            code INTEGER NOT NULL,
            signal INTEGER NOT NULL,
            folder TEXT NOT NULL CHECK(length(folder) <= 4096),
            command TEXT NOT NULL CHECK(length(command) BETWEEN 1 AND 8192),
            favorite INTEGER NOT NULL DEFAULT 0 CHECK(favorite IN (0,1))
        )""")
    }

    override fun onUpgrade(db: SQLiteDatabase, old: Int, new: Int) {
        error("Versión del registro no compatible")
    }

    private fun trim(db: SQLiteDatabase) {
        db.execSQL("""DELETE FROM commands WHERE favorite=0 AND id NOT IN
            (SELECT id FROM commands WHERE favorite=0 ORDER BY id DESC LIMIT 500)""")
    }

    fun append(mode: TabMode, result: CommandResult) {
        if (mode != TabMode.RECORDED || result.pending || result.command.isBlank()) return
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.execSQL("""INSERT INTO commands (started,elapsed,code,signal,folder,command)
                VALUES (?,?,?,?,?,?)""", arrayOf(result.started, result.elapsed, result.code,
                    result.signal, result.directory, result.command))
            trim(db)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun entries(): List<Entry> = readableDatabase.rawQuery(
        "SELECT id,started,elapsed,code,signal,folder,command,favorite FROM commands ORDER BY id DESC LIMIT 600", null
    ).use { c ->
        buildList {
            while (c.moveToNext()) {
                add(Entry(c.getLong(0), CommandResult(c.getLong(1), c.getLong(2), c.getInt(3),
                    c.getInt(4), c.getString(5), c.getString(6)), c.getInt(7) == 1))
            }
        }
    }

    fun toggle(id: Long) {
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.execSQL("""UPDATE commands SET favorite=1-favorite WHERE id=? AND
                (favorite=1 OR (SELECT COUNT(*) FROM commands WHERE favorite=1) < 100)""", arrayOf(id))
            trim(db)
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
    }

    fun remove(id: Long?) {
        if (id == null) writableDatabase.delete("commands",null,null)
        else writableDatabase.delete("commands","id=?", arrayOf(id.toString()))
    }
}
