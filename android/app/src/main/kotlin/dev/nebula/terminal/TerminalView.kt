package dev.nebula.terminal

import android.content.Context
import android.graphics.*
import android.text.InputType
import android.view.*
import android.view.inputmethod.*
import android.os.Bundle
import android.util.TypedValue
import android.view.accessibility.AccessibilityNodeInfo
import kotlin.math.ceil
import kotlin.math.min

internal class TerminalView(context: Context) : View(context) {
    var output: (String) -> Unit = {}
    var paste: (String?) -> Unit = {}
    var resize: (Int, Int) -> Unit = { _, _ -> }
    var scroll: (Int) -> Unit = {}
    var copy: () -> Unit = {}
    var select: () -> Unit = {}
    private val hardware = HardwareText()
    var activeCursor = true
        set(value) {
            if (field == value) return
            // Two visible panes can keep their shells while focus goes A-B-A
            // in a single input turn. Never revive the previous IME binding.
            if (!value) generation++
            hardware.reset()
            field = value
            invalidate()
            if (value) restartKeyboard()
        }
    private var generation = 0
    fun rebind() {
        hardware.reset()
        generation++
        clearBlocks()
        if (hasFocus()) restartKeyboard()
    }

    private fun restartKeyboard() {
        val expected = generation
        post {
            if (expected == generation && activeCursor && hasFocus() && isAttachedToWindow)
                context.getSystemService(InputMethodManager::class.java).restartInput(this)
        }
    }
    var privateTab = false
    var frame: Frame? = null
        set(value) {
            field = value
            contentDescription = if (privateTab) "Terminal privada" else value?.visible.orEmpty().ifBlank { "Terminal" }
            invalidate()
        }
    var zoom: (Int) -> Unit = {}
    var shortcut: (KeyEvent) -> Boolean = { false }
    private var appearance = Appearance()
    private val font = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.MONOSPACE
        fontFeatureSettings = "'liga' 0, 'calt' 0"
    }
    private val block = Paint()
    private var cw = 1f
    private var ch = 1f
    private var baseline = 0f

    fun configure(next: Appearance) {
        appearance = next
        font.typeface = next.typeface(context)
        setBackgroundColor(next.palette.background)
        measureCells()
        invalidate()
    }

    private fun measureCells() {
        clearBlocks()
        if (height <= 0 || width <= 0) return
        font.isFakeBoldText = false
        font.textSkewX = 0f
        font.textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP,
            appearance.size.toFloat(), resources.displayMetrics)
        val spacing = appearance.spacing / 100f
        // Android mksh blanks the prompt when its input area gets too
        // narrow. Keep 20 columns in compact panes and two rows above IME.
        val factor = min(1f, min((height / 2) / (font.fontSpacing * spacing),
            width / (20f * font.measureText("M"))))
        font.textSize = (font.textSize * factor).coerceAtLeast(1f)
        // Some system fonts round the advance to whole pixels.
        while (font.textSize > 1f && font.measureText("M") * 20 > width) {
            font.textSize = (font.textSize - .5f).coerceAtLeast(1f)
        }
        cw = font.measureText("M").coerceAtLeast(1f)
        ch = ceil(font.fontSpacing * spacing).coerceAtMost((height / 2).coerceAtLeast(1).toFloat())
        baseline = (ch - font.descent() - font.ascent()) / 2
        resize(rows, cols)
    }

    val cursorBottom get() = ((frame?.row ?: 0) + 1) * ch
    val rows get() = (height / ch).toInt().coerceIn(2, 160)
    val cols get() = (width / cw).toInt().coerceIn(8, 320)

    init {
        isFocusableInTouchMode = true
        isFocusable = true
        isClickable = true
        setOnLongClickListener { copy(); true }
        importantForAutofill = IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_YES
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        measureCells()
    }

    // The hardware renderer owns the glyph atlas. Reuse display lists for
    // unchanged groups of four rows, keeping the cursor independent.
    private class Block(val node: RenderNode) {
        var runs: List<Frame.Run> = emptyList()
        var offset = 0
        var used = false
    }
    private val blocks = HashMap<Int, Block>()
    private var cold = true
    enum class Cache { DIRECT, SCREEN, HISTORY }
    var cache = Cache.HISTORY
        set(value) {
            if (field == value) return
            field = value
            clearBlocks()
            invalidate()
        }
    var recordedRuns = 0
        private set

    private fun clearBlocks() {
        for (block in blocks.values) block.node.discardDisplayList()
        blocks.clear()
        cold = true
    }

    override fun onDetachedFromWindow() {
        clearBlocks()
        super.onDetachedFromWindow()
    }

    private fun drawBlocks(canvas: Canvas, runs: List<Frame.Run>, offset: Int) {
        // A row moves down one cell when scrolling one line into history.
        // The key locates a candidate only. Output and resize can change the
        // contents at that offset, so every run must still match.
        var first = 0
        while (first < runs.size) {
            val group = Math.floorDiv(runs[first].row - offset, 4)
            val limit = (group + 1) * 4 + offset
            var end = first + 1
            while (end < runs.size && runs[end].row < limit) end++
            val block = blocks.getOrPut(group) {
                val node = RenderNode("Terminal rows")
                node.setPosition(0, 0, width, height)
                node.setClipToBounds(false)
                Block(node)
            }
            block.used = true
            val old = block.runs
            val shift = offset - block.offset
            var same = block.node.hasDisplayList() && old.size == end - first
            if (same) for (i in old.indices) {
                if (!old[i].matches(runs[first + i], shift)) { same = false; break }
            }
            if (!same) {
                val recording = block.node.beginRecording()
                try { drawRuns(recording, runs, first, end) }
                finally { block.node.endRecording() }
                block.offset = offset
                // Do not keep the rest of a superseded frame through a subList.
                block.runs = runs.subList(first, end).toList()
            }
            block.node.translationY = (offset - block.offset) * ch
            canvas.drawRenderNode(block.node)
            first = end
        }
        // Only retain nonempty blocks of the current viewport, even on jumps
        // across the entire archive or a clear that removes every run.
        val entries = blocks.values.iterator()
        while (entries.hasNext()) {
            val block = entries.next()
            if (block.used) block.used = false else {
                block.node.discardDisplayList()
                entries.remove()
            }
        }
    }

    override fun onDraw(canvas: Canvas) {
        recordedRuns = 0
        val screen = frame ?: return
        val palette = appearance.palette
        val runs = screen.runs
        // A newly bound tab should show its first frame without building a cache.
        if (cold || privateTab || !canvas.isHardwareAccelerated || cache == Cache.DIRECT) {
            drawRuns(canvas, runs, 0, runs.size)
            cold = false
        } else drawBlocks(canvas, runs, if (cache == Cache.HISTORY) screen.offset else 0)
        if (screen.highlighted) {
            val y = screen.row * ch
            block.color = (palette.accent and 0x00ffffff) or 0x44000000
            canvas.drawRect(0f, y, width.toFloat(), y + ch, block)
        }
        if (activeCursor && screen.modes and 1 == 0) {
            val x = screen.col.coerceAtMost(cols - 1) * cw
            val y = screen.row * ch
            block.color = palette.accent
            canvas.drawRect(x, y + 1, x + cw * .25f, y + ch - 1, block)
        }
    }

    private fun drawRuns(canvas: Canvas, runs: List<Frame.Run>, start: Int, end: Int) {
        recordedRuns += end - start
        val palette = appearance.palette
        for (i in start until end) {
            val run = runs[i]
            val left = run.col * cw
            val top = run.row * ch
            val inverse = run.style and 64 != 0
            val defaultFg = run.style and 16 != 0
            val defaultBg = run.style and 32 != 0
            block.color = when {
                inverse && defaultFg -> palette.text
                !inverse && defaultBg -> palette.background
                else -> run.bg
            }
            canvas.drawRect(left, top, left + run.width * cw, top + ch, block)
            font.color = when {
                inverse && defaultBg -> palette.background
                !inverse && defaultFg -> palette.text
                else -> run.fg
            }
            font.isFakeBoldText = run.style and 1 != 0
            font.isUnderlineText = run.style and 2 != 0
            font.textSkewX = if (run.style and 4 != 0) -0.2f else 0f
            font.alpha = if (run.style and 8 != 0) 155 else 255
            canvas.drawText(run.text, left, top + baseline, font)
        }
    }

    override fun performClick(): Boolean {
        select()
        super.performClick()
        requestFocus()
        context.getSystemService(InputMethodManager::class.java).showSoftInput(this, 0)
        return true
    }

    private var remainder = 0f
    private val gesture = GestureDetector(context, object : GestureDetector.SimpleOnGestureListener() {
        override fun onDown(e: MotionEvent): Boolean { remainder = 0f; return true }
        override fun onSingleTapUp(e: MotionEvent) = performClick()
        override fun onLongPress(e: MotionEvent) { performLongClick() }
        override fun onScroll(e1: MotionEvent?, e2: MotionEvent, dx: Float, dy: Float): Boolean {
            remainder -= dy
            val lines = (remainder / ch).toInt()
            if (lines != 0) { scroll(lines); remainder -= lines * ch }
            return true
        }
    })

    private var pinching = false
    private val pinch = ScaleGestureDetector(context, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        private var scale = 1f
        override fun onScaleBegin(detector: ScaleGestureDetector): Boolean {
            scale = 1f
            return true
        }
        override fun onScale(detector: ScaleGestureDetector): Boolean {
            scale *= detector.scaleFactor
            if (scale > 1.09f || scale < .91f) {
                zoom(if (scale > 1) 1 else -1)
                scale = 1f
            }
            return true
        }
    }).apply { isQuickScaleEnabled = false }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_DOWN) {
            select()
            pinching = false
        }
        if (!pinching && event.pointerCount > 1) {
            pinching = true
            val cancel = MotionEvent.obtain(event)
            cancel.action = MotionEvent.ACTION_CANCEL
            gesture.onTouchEvent(cancel)
            cancel.recycle()
        }
        pinch.onTouchEvent(event)
        if (!pinching) gesture.onTouchEvent(event)
        return true
    }

    override fun onGenericMotionEvent(event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_BUTTON_PRESS &&
            event.actionButton == MotionEvent.BUTTON_SECONDARY) return performLongClick()
        if (event.actionMasked != MotionEvent.ACTION_SCROLL) return super.onGenericMotionEvent(event)
        val amount = event.getAxisValue(MotionEvent.AXIS_VSCROLL)
        if (amount == 0f) return false
        if (event.metaState and KeyEvent.META_CTRL_ON != 0) zoom(if (amount > 0) 1 else -1)
        else scroll((amount * 3).toInt())
        return true
    }

    override fun onInitializeAccessibilityNodeInfo(info: AccessibilityNodeInfo) {
        super.onInitializeAccessibilityNodeInfo(info)
        info.isScrollable = true
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD)
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD)
        info.addAction(AccessibilityNodeInfo.AccessibilityAction(ACTION_PLUS, "Ampliar texto"))
        info.addAction(AccessibilityNodeInfo.AccessibilityAction(ACTION_MINUS, "Reducir texto"))
        if (privateTab) info.removeAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_LONG_CLICK)
    }

    override fun performAccessibilityAction(action: Int, arguments: Bundle?): Boolean {
        when (action) {
            AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD -> scroll((rows - 1).coerceAtLeast(1))
            AccessibilityNodeInfo.ACTION_SCROLL_FORWARD -> scroll(-(rows - 1).coerceAtLeast(1))
            ACTION_PLUS -> zoom(1)
            ACTION_MINUS -> zoom(-1)
            else -> return super.performAccessibilityAction(action, arguments)
        }
        return true
    }

    private companion object {
        const val ACTION_PLUS = 0x01020001
        const val ACTION_MINUS = 0x01020002
    }

    override fun onFocusChanged(gainFocus: Boolean, direction: Int, old: Rect?) {
        super.onFocusChanged(gainFocus, direction, old)
        if (!gainFocus) hardware.reset()
    }

    override fun onCheckIsTextEditor() = true
    override fun onCreateInputConnection(info: EditorInfo): InputConnection {
        info.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or
            InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        info.imeOptions = EditorInfo.IME_ACTION_NONE or EditorInfo.IME_FLAG_NO_EXTRACT_UI or
            EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        val binding = generation
        return object : BaseInputConnection(this, false) {
            private var closed = false
            private fun current() = !closed && binding == generation && activeCursor && hasFocus()
            override fun closeConnection() {
                closed = true
                super.closeConnection()
            }
            override fun commitText(text: CharSequence?, newCursorPosition: Int): Boolean {
                if (!current()) return false
                hardware.reset()
                val s = text?.toString().orEmpty()
                if (s == "\n" || s == "\r\n") output("\r")
                else if (s.any { it.code < 32 }) paste(s)
                else output(s)
                return true
            }
            override fun deleteSurroundingText(beforeLength: Int, afterLength: Int): Boolean {
                if (!current()) return false
                output("\u007f".repeat(beforeLength.coerceIn(0, 256)) + "\u001b[3~".repeat(afterLength.coerceIn(0, 256)))
                return true
            }
            override fun performEditorAction(actionCode: Int): Boolean { if (!current()) return false; output("\r"); return true }
            override fun sendKeyEvent(event: KeyEvent) = current() && this@TerminalView.dispatchKeyEvent(event)
            override fun performContextMenuAction(id: Int): Boolean {
                if (!current()) return false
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
        if (KeyEvent.isModifierKey(keyCode)) return super.onKeyDown(keyCode, event)
        if (shortcut(event)) { hardware.reset(); return true }
        val rightAlt = event.metaState and KeyEvent.META_ALT_RIGHT_ON != 0
        if (!event.isMetaPressed && (!event.isCtrlPressed || rightAlt) &&
            (event.isPrintingKey || keyCode == KeyEvent.KEYCODE_SPACE)) {
            val text = hardware.printable(event)
            if (text != null) {
                if (text.isNotEmpty()) output(text)
                return true
            }
        }
        hardware.reset()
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
        val direction = when (keyCode) {
            KeyEvent.KEYCODE_DPAD_UP -> "A"
            KeyEvent.KEYCODE_DPAD_DOWN -> "B"
            KeyEvent.KEYCODE_DPAD_RIGHT -> "C"
            KeyEvent.KEYCODE_DPAD_LEFT -> "D"
            else -> null
        }
        if (direction != null) {
            val modifier = 1 + (if (event.isShiftPressed) 1 else 0) +
                (if (event.isAltPressed) 2 else 0) + (if (event.isCtrlPressed) 4 else 0)
            if (modifier == 1) arrow(direction) else output("\u001b[1;$modifier$direction")
            return true
        }
        val value = when (keyCode) {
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
                if (event.isMetaPressed) return super.onKeyDown(keyCode, event)
                val text = hardware.printable(event) ?: return super.onKeyDown(keyCode, event)
                if (text.isNotEmpty()) output(text)
                return true
            }
        }
        output(if (event.isAltPressed) "\u001b$value" else value)
        return true
    }
}
