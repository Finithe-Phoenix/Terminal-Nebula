package dev.nebula.terminal

import android.view.KeyEvent

/** xterm keyboard protocol shared by hardware events and the touch strip. */
internal object TerminalKeys {
    private val functions = listOf(15, 17, 18, 19, 20, 21, 23, 24)

    fun supports(code: Int) = when (code) {
        in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F12,
        KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
        KeyEvent.KEYCODE_MOVE_HOME, KeyEvent.KEYCODE_MOVE_END, KeyEvent.KEYCODE_INSERT,
        KeyEvent.KEYCODE_FORWARD_DEL, KeyEvent.KEYCODE_PAGE_UP, KeyEvent.KEYCODE_PAGE_DOWN -> true
        else -> false
    }

    fun encode(code: Int, shift: Boolean = false, alt: Boolean = false, ctrl: Boolean = false,
               application: Boolean = false): String {
        val mod = 1 + (if (shift) 1 else 0) + (if (alt) 2 else 0) + (if (ctrl) 4 else 0)
        fun tilde(n: Int) = if (mod == 1) "\u001b[$n~" else "\u001b[$n;$mod~"
        val end = when (code) {
            KeyEvent.KEYCODE_DPAD_UP -> 'A'
            KeyEvent.KEYCODE_DPAD_DOWN -> 'B'
            KeyEvent.KEYCODE_DPAD_RIGHT -> 'C'
            KeyEvent.KEYCODE_DPAD_LEFT -> 'D'
            KeyEvent.KEYCODE_MOVE_HOME -> 'H'
            KeyEvent.KEYCODE_MOVE_END -> 'F'
            in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F4 -> 'P' + (code - KeyEvent.KEYCODE_F1)
            in KeyEvent.KEYCODE_F5..KeyEvent.KEYCODE_F12 -> return tilde(functions[code - KeyEvent.KEYCODE_F5])
            KeyEvent.KEYCODE_INSERT -> return tilde(2)
            KeyEvent.KEYCODE_FORWARD_DEL -> return tilde(3)
            KeyEvent.KEYCODE_PAGE_UP -> return tilde(5)
            KeyEvent.KEYCODE_PAGE_DOWN -> return tilde(6)
            else -> error("Unsupported terminal key")
        }
        if (mod != 1) return "\u001b[1;$mod$end"
        return if (application || code in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F4) "\u001bO$end" else "\u001b[$end"
    }
}
