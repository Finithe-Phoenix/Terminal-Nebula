package dev.nebula.terminal

import android.view.KeyCharacterMap
import android.view.KeyEvent

/** Per-pane composition for physical keys consumed before the Android IME. */
internal class HardwareText {
    private var pending = 0
    fun reset() { pending = 0 }

    fun printable(event: KeyEvent): String? {
        val rightAlt = event.metaState and KeyEvent.META_ALT_RIGHT_ON != 0
        val code = if (rightAlt) event.getUnicodeChar(event.metaState and KeyEvent.META_CTRL_MASK.inv())
            else event.unicodeChar
        // Right Alt is AltGr only when it selects another layout character.
        // Keep terminal Meta shortcuts on layouts where it does not.
        val plain = if (rightAlt) event.getUnicodeChar(event.metaState and
            (KeyEvent.META_ALT_MASK or KeyEvent.META_CTRL_MASK).inv()) else code
        return compose(code, event.isAltPressed, rightAlt, plain)
    }

    fun compose(code: Int, alt: Boolean, rightAlt: Boolean = false, plain: Int = code): String? {
        val meta = alt && !(rightAlt && code != plain)
        if (code == 0) return null
        val accent = pending
        reset()
        if (code and KeyCharacterMap.COMBINING_ACCENT != 0) {
            pending = code and KeyCharacterMap.COMBINING_ACCENT_MASK
            return if (accent == 0) "" else String(Character.toChars(accent))
        }
        val combined = if (accent == 0) 0 else KeyCharacterMap.getDeadChar(accent, code)
        return buildString {
            if (meta) append('\u001b')
            if (accent != 0 && combined == 0) appendCodePoint(accent)
            appendCodePoint(if (combined == 0) code else combined)
        }
    }
}
