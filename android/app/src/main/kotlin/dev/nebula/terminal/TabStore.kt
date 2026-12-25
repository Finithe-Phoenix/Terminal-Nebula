package dev.nebula.terminal

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.io.File
import java.io.IOException

/** Null result means interrupted on the next cold start, never a live process. */
internal data class SavedTab(
    val id: Int, val selected: Boolean, val folder: String?,
    val rows: Int, val cols: Int, val result: Int?
) {
    fun resolve(home: File): File? {
        val name = folder ?: return null
        if (name.isEmpty()) return home
        if (name.length > 4096 || name.startsWith('/') || name.split('/').any { it == ".." }) return null
        return try {
            File(home, name).canonicalFile.takeIf { it.startsWith(home) && it.isDirectory && it.canExecute() }
        } catch (_: IOException) { null }
    }
}

internal class TabStore(context: Context, name: String = "layout.db") :
    SQLiteOpenHelper(context, name, null, 1) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE tabs(
            position INTEGER PRIMARY KEY CHECK(position BETWEEN 0 AND 5),
            number INTEGER UNIQUE NOT NULL CHECK(number BETWEEN 1 AND 2147483646),
            selected INTEGER NOT NULL CHECK(selected IN (0,1)),
            folder TEXT CHECK(length(folder) <= 4096),
            rows INTEGER NOT NULL CHECK(rows BETWEEN 2 AND 160),
            cols INTEGER NOT NULL CHECK(cols BETWEEN 8 AND 320),
            result INTEGER CHECK(result BETWEEN -1 AND 255)
        )""")
    }

    override fun onUpgrade(db: SQLiteDatabase, old: Int, new: Int) {
        error("Versión de pestañas no compatible")
    }

    fun read(): List<SavedTab> = readableDatabase.rawQuery(
        "SELECT number,selected,folder,rows,cols,result FROM tabs ORDER BY position LIMIT 6", null
    ).use { cursor ->
        buildList {
            while (cursor.moveToNext()) {
                add(SavedTab(cursor.getInt(0), cursor.getInt(1) == 1, cursor.getString(2),
                    cursor.getInt(3), cursor.getInt(4), if (cursor.isNull(5)) null else cursor.getInt(5)))
            }
        }
    }

    fun save(tabs: List<SavedTab>) {
        require(tabs.size <= 6)
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.delete("tabs", null, null)
            for ((index, tab) in tabs.withIndex()) {
                db.execSQL("INSERT INTO tabs VALUES (?,?,?,?,?,?,?)",
                    arrayOf(index, tab.id, if (tab.selected) 1 else 0, tab.folder,
                        tab.rows, tab.cols, tab.result))
            }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }
}
