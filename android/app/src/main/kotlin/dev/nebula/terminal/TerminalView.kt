package dev.nebula.terminal

import android.content.Context
import android.graphics.*
import android.text.InputType
import android.view.*
import android.view.inputmethod.*
import kotlin.math.ceil

internal class TerminalView(context: Context) : View(context) {
    var output: (String) -> Unit = {}
    var paste: (String?) -> Unit = {}
    var resize: (Int, Int) -> Unit = { _, _ -> }
    var scroll: (Int) -> Unit = {}
    var copy: () -> Unit = {}
    var privateTab = false
    var frame: Frame? = null
        set(value) {
            field = value
            contentDescription = if (privateTab) "Terminal privada" else value?.visible.orEmpty().ifBlank { "Terminal" }
            invalidate()
        }
    private val font = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.MONOSPACE
        textSize = resources.displayMetrics.scaledDensity * 14
    }
    private val block = Paint()
    private val cw = font.measureText("M")
    private val ch = ceil(font.fontSpacing * 1.17f)
    private val baseline = (ch - font.descent() - font.ascent()) / 2
    val rows get() = (height / ch).toInt().coerceIn(2, 160)
    val cols get() = (width / cw).toInt().coerceIn(8, 320)

    init {
        isFocusableInTouchMode = true
        isFocusable = true
        isClickable = true
        importantForAutofill = IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_YES
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        if (w > 0 && h > 0) resize(rows, cols)
    }

    override fun onDraw(canvas: Canvas) {
        val screen = frame ?: return
        for (run in screen.runs) {
            val left = run.col * cw
            val top = run.row * ch
            block.color = run.bg
            canvas.drawRect(left, top, left + run.width * cw, top + ch, block)
            font.color = run.fg
            font.isFakeBoldText = run.style and 1 != 0
            font.isUnderlineText = run.style and 2 != 0
            font.textSkewX = if (run.style and 4 != 0) -0.2f else 0f
            font.alpha = if (run.style and 8 != 0) 155 else 255
            canvas.drawText(run.text, left, top + baseline, font)
        }
        if (screen.modes and 1 == 0) {
            val x = screen.col.coerceAtMost(cols - 1) * cw
            val y = screen.row * ch
            block.color = Color.rgb(87, 230, 195)
            canvas.drawRect(x, y + 1, x + cw * .25f, y + ch - 1, block)
        }
    }

    override fun performClick(): Boolean {
        super.performClick()
        requestFocus()
        context.getSystemService(InputMethodManager::class.java).showSoftInput(this, 0)
        return true
    }

    private var remainder = 0f
    private val gesture = GestureDetector(context, object : GestureDetector.SimpleOnGestureListener() {
        override fun onDown(e: MotionEvent): Boolean { remainder = 0f; return true }
        override fun onSingleTapUp(e: MotionEvent) = performClick()
        override fun onLongPress(e: MotionEvent) = copy()
        override fun onScroll(e1: MotionEvent?, e2: MotionEvent, dx: Float, dy: Float): Boolean {
            remainder -= dy
            val lines = (remainder / ch).toInt()
            if (lines != 0) { scroll(lines); remainder -= lines * ch }
            return true
        }
    })

    override fun onTouchEvent(event: MotionEvent) = gesture.onTouchEvent(event)
    override fun onGenericMotionEvent(event: MotionEvent): Boolean {
        if (event.action != MotionEvent.ACTION_SCROLL) return super.onGenericMotionEvent(event)
        scroll((event.getAxisValue(MotionEvent.AXIS_VSCROLL) * 3).toInt())
        return true
    }

    override fun onCheckIsTextEditor() = true
    override fun onCreateInputConnection(info: EditorInfo): InputConnection {
        info.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or
            InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        info.imeOptions = EditorInfo.IME_ACTION_NONE or EditorInfo.IME_FLAG_NO_EXTRACT_UI or
            EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        return object : BaseInputConnection(this, false) {
            override fun commitText(text: CharSequence?, newCursorPosition: Int): Boolean {
                val s = text?.toString().orEmpty()
                if (s == "\n" || s == "\r\n") output("\r")
                else if (s.any { it.code < 32 }) paste(s)
                else output(s)
                return true
            }
            override fun deleteSurroundingText(beforeLength: Int, afterLength: Int): Boolean {
                output("\u007f".repeat(beforeLength.coerceIn(0, 256)) + "\u001b[3~".repeat(afterLength.coerceIn(0, 256)))
                return true
            }
            override fun performEditorAction(actionCode: Int): Boolean { output("\r"); return true }
            override fun sendKeyEvent(event: KeyEvent) = this@TerminalView.dispatchKeyEvent(event)
            override fun performContextMenuAction(id: Int): Boolean {
                if (id == android.R.id.paste) { paste(null); return true }
                return false
            }
        }
    }

    fun arrow(direction: String) = output((if ((frame?.modes ?: 0) and 2 != 0) "\u001bO" else "\u001b[") + direction)

    // Keep direct keyboard events in arrival order even while an IME starts
    // or changes focus. Soft keyboard composition still uses InputConnection.
    override fun onKeyPreIme(keyCode: Int, event: KeyEvent): Boolean {
        if (event.isFromSource(InputDevice.SOURCE_KEYBOARD) &&
            event.flags and KeyEvent.FLAG_SOFT_KEYBOARD == 0 && !event.isMetaPressed &&
            (event.isPrintingKey || keyCode == KeyEvent.KEYCODE_SPACE ||
                keyCode == KeyEvent.KEYCODE_ENTER || keyCode == KeyEvent.KEYCODE_NUMPAD_ENTER ||
                keyCode == KeyEvent.KEYCODE_DEL || keyCode == KeyEvent.KEYCODE_TAB)) {
            if (event.action == KeyEvent.ACTION_UP) return true
            if (event.action == KeyEvent.ACTION_DOWN) return onKeyDown(keyCode, event)
        }
        return super.onKeyPreIme(keyCode, event)
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (event.isCtrlPressed && event.isShiftPressed && keyCode == KeyEvent.KEYCODE_V) {
            paste(null); return true
        }
        if (event.isCtrlPressed && event.isShiftPressed && keyCode == KeyEvent.KEYCODE_C) {
            copy(); return true
        }
        if (event.isCtrlPressed && keyCode in KeyEvent.KEYCODE_A..KeyEvent.KEYCODE_Z) {
            output((keyCode - KeyEvent.KEYCODE_A + 1).toChar().toString())
            return true
        }
        val value = when (keyCode) {
            KeyEvent.KEYCODE_DPAD_UP -> return true.also { arrow("A") }
            KeyEvent.KEYCODE_DPAD_DOWN -> return true.also { arrow("B") }
            KeyEvent.KEYCODE_DPAD_RIGHT -> return true.also { arrow("C") }
            KeyEvent.KEYCODE_DPAD_LEFT -> return true.also { arrow("D") }
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> "\r"
            KeyEvent.KEYCODE_DEL -> "\u007f"
            KeyEvent.KEYCODE_FORWARD_DEL -> "\u001b[3~"
            KeyEvent.KEYCODE_ESCAPE -> "\u001b"
            KeyEvent.KEYCODE_TAB -> if (event.isShiftPressed) "\u001b[Z" else "\t"
            KeyEvent.KEYCODE_MOVE_HOME -> "\u001b[H"
            KeyEvent.KEYCODE_MOVE_END -> "\u001b[F"
            KeyEvent.KEYCODE_PAGE_UP -> "\u001b[5~"
            KeyEvent.KEYCODE_PAGE_DOWN -> "\u001b[6~"
            else -> {
                val code = event.unicodeChar
                if (code <= 0 || event.isMetaPressed) return super.onKeyDown(keyCode, event)
                String(Character.toChars(code))
            }
        }
        output(if (event.isAltPressed) "\u001b$value" else value)
        return true
    }
}
