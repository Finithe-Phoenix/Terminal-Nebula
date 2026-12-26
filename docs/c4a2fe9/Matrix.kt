package dev.nebula.terminal

import android.view.KeyEvent as K

fun main() {
    val plain = mapOf(K.KEYCODE_MOVE_HOME to "H", K.KEYCODE_MOVE_END to "F",
        K.KEYCODE_DPAD_UP to "A", K.KEYCODE_DPAD_DOWN to "B", K.KEYCODE_DPAD_LEFT to "D", K.KEYCODE_DPAD_RIGHT to "C",
        K.KEYCODE_INSERT to "2~", K.KEYCODE_FORWARD_DEL to "3~", K.KEYCODE_PAGE_UP to "5~", K.KEYCODE_PAGE_DOWN to "6~",
        K.KEYCODE_F1 to "P", K.KEYCODE_F2 to "Q", K.KEYCODE_F3 to "R", K.KEYCODE_F4 to "S",
        K.KEYCODE_F5 to "15~", K.KEYCODE_F6 to "17~", K.KEYCODE_F7 to "18~", K.KEYCODE_F8 to "19~",
        K.KEYCODE_F9 to "20~", K.KEYCODE_F10 to "21~", K.KEYCODE_F11 to "23~", K.KEYCODE_F12 to "24~")
    check((0..400).filter { TerminalKeys.supports(it) }.toSet() == plain.keys)
    var count = 0
    for ((code, seq) in plain) for (app in listOf(false,true)) for (bits in 0..7) {
        val prefix = if (seq.endsWith('~') || bits != 0) "[" else if (app || seq in listOf("P","Q","R","S")) "O" else "["
        val suffix = if (bits == 0) seq else seq.dropLast(1).ifEmpty { "1" } + ";" + (bits+1) + seq.last()
        val actual = TerminalKeys.encode(code,bits and 1 != 0,bits and 2 != 0,bits and 4 != 0,app)
        check(actual == "\u001b" + prefix + suffix) { "code=$code bits=$bits app=$app" }
        count++
    }
    println("OK, JVM encoder, $count sequences, 22 keys, 8 modifier combinations, 2 cursor modes")
}
