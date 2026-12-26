package dev.nebula.terminal

// Shared by the service, SQLite layout and every tab entry point.
internal const val MAX_TABS = 20

/** Slots contain tab numbers, not PIDs or positions in the tab strip. */
internal data class Panels(
    val ids: List<Int> = emptyList(),
    val columns: Boolean = true,
    val x: Int = 50,
    val y: Int = 50
) {
    init {
        require(ids.size <= 4 && ids.distinct().size == ids.size)
        require(x in 25..75 && y in 25..75)
    }

    fun select(id: Int, previous: Int?): Panels {
        if (id in ids) return this
        if (ids.isEmpty()) return copy(ids = listOf(id))
        val next = ids.toMutableList()
        next[ids.indexOf(previous).coerceAtLeast(0)] = id
        return copy(ids = next)
    }

    fun remove(id: Int) = copy(ids = ids - id)

    fun arrange(count: Int, across: Boolean, current: Int, available: List<Int>): Panels {
        require(count in 1..4 && current in available && count <= available.size)
        val order = (ids + available).distinct().filter { it in available }
        val chosen = order.take(count).toMutableList()
        if (current !in chosen) chosen[chosen.lastIndex] = current
        return copy(ids = chosen, columns = across)
    }

    companion object {
        fun validName(name: String) = name.length <= 24 && name.all {
            it.isLetterOrDigit() || it in " ._-"
        }
    }
}
