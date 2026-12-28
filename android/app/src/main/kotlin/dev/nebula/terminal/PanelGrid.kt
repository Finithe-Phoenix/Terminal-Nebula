package dev.nebula.terminal

import android.content.Context
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.abs

/** Allocate up to four reusable surfaces on demand. Each resize goes to the PTY occupying that cell only. */
internal class PanelGrid(
    context: Context,
    initialPanels: Int,
    private val select: (Shell) -> Unit,
    private val resize: (Shell, Int, Int) -> Unit,
    private val changed: (Panels) -> Unit,
    private val bind: (TerminalView) -> Unit
) : ViewGroup(context) {
    private fun dp(n: Int) = (resources.displayMetrics.density * n).toInt()
    private var colors = Palette.VIOLET
    private var panels = Panels()
    private var visibleTabs = emptyList<Shell>()
    private var active = 0
    private var compact = false
    private val multiple get() = panels.ids.size > 1 && !compact
    private var appearance: Appearance? = null
    private val cells = mutableListOf<Cell>()
    private val vertical = divider(true)
    private val horizontal = divider(false)
    val focused get() = cells[active].surface
    val allocated get() = cells.size

    private inner class Cell(index: Int) : LinearLayout(this@PanelGrid.context) {
        val box = Rect()
        val heading = TextView(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            typeface = Typeface.MONOSPACE
            textSize = 12f
            setSingleLine()
            ellipsize = TextUtils.TruncateAt.END
            setPadding(dp(10), 0, dp(8), 0)
            setOnClickListener { choose(index) }
            isFocusable = false
        }
        val surface = TerminalView(context)

        init {
            orientation = VERTICAL
            addView(heading, -1, dp(32))
            surface.select = { choose(index) }
            surface.resize = { h, w ->
                visibleTabs.getOrNull(index)?.let { resize(it, h, w) }
            }
            bind(surface)
            appearance?.let(surface::configure)
            addView(surface, LayoutParams(-1, 0, 1f))
        }
    }

    init { ensureCells(initialPanels) }

    private fun ensureCells(count: Int) {
        require(count in 1..4)
        while (cells.size < count) {
            val index = cells.size
            val cell = Cell(index)
            cells.add(cell)
            // Dividers must be above the cells for touch and drawing order.
            addView(cell, index)
        }
    }

    fun tab(view: TerminalView) = visibleTabs.getOrNull(cells.indexOfFirst { it.surface === view })
    private fun choose(index: Int) {
        if (index != active) visibleTabs.getOrNull(index)?.let(select)
    }

    fun configure(appearance: Appearance) {
        this.appearance = appearance
        colors = appearance.palette
        for (cell in cells) cell.surface.configure(appearance)
        style()
    }

    fun display(layout: Panels, tabs: List<Shell>, focus: Shell?) {
        ensureCells(layout.ids.size.coerceAtLeast(1))
        val old = visibleTabs
        val sameGeometry = layout.ids.size == panels.ids.size && layout.columns == panels.columns &&
            layout.x == panels.x && layout.y == panels.y
        val oldActive = active
        panels = layout
        visibleTabs = layout.ids.map { id -> tabs.first { it.id == id } }
        active = visibleTabs.indexOf(focus).coerceAtLeast(0)
        for ((index, cell) in cells.withIndex()) {
            val view = cell.surface
            val session = visibleTabs.getOrNull(index)
            if (session !== old.getOrNull(index)) {
                view.rebind()
                view.privateTab = session?.mode == TabMode.PRIVATE
                view.frame = session?.frame
                if (session != null && view.width > 0 && view.height > 0)
                    resize(session, view.rows, view.cols)
            }
            view.isFocusableInTouchMode = index == active
            view.isFocusable = index == active
        }
        if (sameGeometry && oldActive == active) {
            if (multiple) visibleTabs.indices.forEach(::caption)
        } else {
            style()
            requestLayout()
        }
        if (!focused.requestFocus()) post { focused.requestFocus() }
    }

    fun update(shell: Shell) {
        val i = visibleTabs.indexOf(shell)
        if (i < 0) return
        val view = cells[i].surface
        if (view.frame !== shell.frame) view.frame = shell.frame
        if (multiple) caption(i)
    }

    private fun caption(i: Int) {
        val session = visibleTabs.getOrNull(i) ?: return
        val last = session.last
        val state = when {
            session.mode == TabMode.PRIVATE -> ""
            session.finished -> "   ·   salida"
            last?.pending == true -> "   ·   en curso"
            last != null && last.code >= 0 -> "   ·   código ${last.code}"
            else -> ""
        }
        val brief = cells[i].box.width() < dp(260)
        val title = if (brief) "${i + 1}  ${session.label}" else "${i + 1}   ${session.label}$state"
        if (cells[i].heading.text != title) cells[i].heading.text = title
    }

    private fun style() {
        for (i in cells.indices) {
            val selected = i == active
            val shown = if (multiple) i in visibleTabs.indices else selected
            cells[i].visibility = if (shown) VISIBLE else GONE
            cells[i].heading.visibility = if (multiple) VISIBLE else GONE
            cells[i].heading.setTextColor(if (selected) colors.accent else colors.muted)
            cells[i].heading.setBackgroundColor(if (selected) colors.active else colors.key)
            cells[i].heading.isSelected = selected
            cells[i].surface.activeCursor = selected
            caption(i)
            val inset = if (multiple) dp(2) else 0
            cells[i].setPadding(inset, inset, inset, inset)
            cells[i].background = if (!multiple) null else GradientDrawable().apply {
                setColor(this@PanelGrid.colors.background)
                setStroke(inset, if (selected) this@PanelGrid.colors.accent else this@PanelGrid.colors.key)
                cornerRadius = dp(7).toFloat()
            }
            val params = cells[i].surface.layoutParams as LinearLayout.LayoutParams
            val margin = if (multiple) dp(8) else 0
            params.setMargins(margin, margin, margin, margin)
        }
        // Keep the column grip visible even at the centre intersection.
        vertical.setPadding(0, 0, 0, if (panels.ids.size == 4) dp(58) else 0)
        for (bar in listOf(vertical, horizontal)) {
            bar.setTextColor(colors.muted)
            bar.setBackgroundColor(colors.background)
        }
    }

    private fun divider(across: Boolean) = TextView(context).apply {
        text = if (across) "⋮" else "⋯"
        textSize = 15f
        gravity = Gravity.CENTER
        includeFontPadding = false
        contentDescription = if (across) "Ajustar columnas" else "Ajustar filas"
        val slop = ViewConfiguration.get(context).scaledTouchSlop
        var startX = 0f
        var startY = 0f
        var atCrossing = false
        var moveX = across
        var initial = Panels()
        var moved = false
        fun setRatio(value: Int, x: Boolean = across) {
            if (value == (if (x) panels.x else panels.y)) return
            panels = if (x) panels.copy(x = value) else panels.copy(y = value)
            this@PanelGrid.requestLayout()
        }
        setOnClickListener {
            val current = if (across) panels.x else panels.y
            setRatio(when { current < 50 -> 50; current < 65 -> 65; else -> 35 })
            changed(panels)
        }
        isFocusable = false
        setOnTouchListener { _, e ->
            val dx = e.rawX - startX
            val dy = e.rawY - startY
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    moved = false
                    initial = panels
                    startX = e.rawX
                    startY = e.rawY
                    // The horizontal divider is drawn on top at the junction.
                    // Choose the drag direction once, after crossing touch slop.
                    atCrossing = !across && panels.ids.size == 4 &&
                        abs(e.x - cells[0].box.right - gap() / 2f) <= gap()
                }
                MotionEvent.ACTION_MOVE -> {
                    if (!moved && maxOf(abs(dx), abs(dy)) > slop) {
                        moveX = if (atCrossing) abs(dx) > abs(dy) else across
                        moved = true
                    }
                    val span = if (moveX) this@PanelGrid.width else this@PanelGrid.height
                    if (moved && span > 0) {
                        val value = if (moveX) initial.x + dx * 100 / span else initial.y + dy * 100 / span
                        setRatio(value.toInt().coerceIn(25, 75), moveX)
                    }
                }
                MotionEvent.ACTION_CANCEL -> if (moved) {
                    panels = initial
                    this@PanelGrid.requestLayout()
                }
                MotionEvent.ACTION_UP -> if (moved) changed(panels) else performClick()
            }
            true
        }
        this@PanelGrid.addView(this)
    }

    private fun exact(n: Int) = MeasureSpec.makeMeasureSpec(n.coerceAtLeast(0), MeasureSpec.EXACTLY)
    private fun gap() = dp(20)

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val w = MeasureSpec.getSize(widthMeasureSpec)
        val h = MeasureSpec.getSize(heightMeasureSpec)
        setMeasuredDimension(w, h)
        val n = visibleTabs.size
        val splitX = n >= 3 || (n == 2 && panels.columns)
        val splitY = n >= 3 || (n == 2 && !panels.columns)
        val tiny = w < dp(if (splitX) 284 else 132) || h < dp(if (splitY) 212 else 96)
        if (tiny != compact) { compact = tiny; style() }
        val dx = if (multiple && splitX) gap() else 0
        val dy = if (multiple && splitY) gap() else 0
        fun cut(span: Int, percent: Int, min: Int): Int {
            val limit = min.coerceAtMost(span / 2)
            return (span * percent / 100).coerceIn(limit, span - limit)
        }
        val x = if (dx > 0) cut(w - dx, panels.x, dp(180)) else w
        val y = if (dy > 0) cut(h - dy, panels.y, dp(96)) else h
        vertical.visibility = if (dx > 0) VISIBLE else GONE
        horizontal.visibility = if (dy > 0) VISIBLE else GONE
        vertical.measure(exact(dx), exact(if (n == 3) y else h))
        horizontal.measure(exact(w), exact(dy))
        for ((i, cell) in cells.withIndex()) {
            if (cell.visibility == GONE) continue
            val right = dx > 0 && i % 2 == 1
            val bottom = dy > 0 && (i >= 2 || n == 2 && i == 1)
            val box = cells[i].box
            box.set(if (right) x + dx else 0, if (bottom) y + dy else 0,
                if (right || (bottom && n == 3)) w else x, if (bottom) h else y)
            if (multiple) caption(i)
            cell.measure(exact(box.width()), exact(box.height()))
        }
    }

    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        for ((i, cell) in cells.withIndex()) {
            if (cell.visibility != GONE) cells[i].box.let { cell.layout(it.left, it.top, it.right, it.bottom) }
        }
        val x = cells[0].box.right
        val y = cells[0].box.bottom
        if (vertical.visibility == VISIBLE) vertical.layout(x, 0, x + gap(), vertical.measuredHeight)
        if (horizontal.visibility == VISIBLE) horizontal.layout(0, y, width, y + gap())
    }
}
