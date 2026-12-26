package dev.nebula.terminal
fun main() {
    var cases = 0
    fun checkSelection(available: List<Int>, order: List<Int>) {
        for (across in listOf(true,false)) {
            val start = Panels(order, across, 37, 68)
            for (active in order) {
                for (dest in available) {
                    val next = start.select(dest, active)
                    check(dest in next.ids && next.ids.size == order.size)
                    check(next.x == start.x && next.y == start.y)
                    if (dest in order) check(next == start)
                    else check(next.ids.indexOf(dest) == order.indexOf(active))
                    check(next.remove(dest).ids == next.ids.filter { it != dest })
                    for (n in 1..minOf(4, available.size)) {
                        val grid = next.arrange(n, !across, dest, available)
                        check(grid.ids.size == n && dest in grid.ids && grid.ids.all { it in available })
                        check(grid.columns != across)
                        cases++
                    }
                }
            }
        }
    }
    for (size in 1..6) {
        val available = (1..size).toList()
        fun generate(order: List<Int>) {
            checkSelection(available, order)
            if (order.size < 4) (available - order).forEach { generate(order + it) }
        }
        generate(emptyList())
    }
    val allTabs = (1..MAX_TABS).toList()
    for (offset in allTabs.indices) {
        val ring = allTabs.drop(offset) + allTabs.take(offset)
        for (n in 1..4) checkSelection(allTabs, ring.take(n))
        checkSelection(allTabs, ring.takeLast(4).reversed())
    }
    check(!Panels.validName("test\n") && !Panels.validName("x".repeat(25)))
    check(Panels.validName("Mi aplicación-2.1"))
    println("$cases transitions passed")
}
