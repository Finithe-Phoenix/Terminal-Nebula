package dev.nebula.terminal

import android.app.Activity
import android.app.Dialog
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.content.res.ColorStateList
import android.view.Gravity
import android.view.Window
import android.widget.*

internal fun keycap(color: Int, radius: Int): RippleDrawable = keycap(ColorStateList.valueOf(color), radius)

internal fun keycap(color: ColorStateList, radius: Int) = RippleDrawable(
    ColorStateList.valueOf(0x38ffffff), GradientDrawable().apply {
        cornerRadius = radius.toFloat()
        setColor(color)
    }, null
)

/** The preview uses sample text only. A draft never resizes a live PTY. */
internal class AppearanceDialog(
    private val app: Activity, original: Appearance, save: (Appearance) -> Unit
) : Dialog(app) {
    private var draft = original
    private val colors = original.palette
    private val body = row().apply { orientation = LinearLayout.VERTICAL }
    private val updates = mutableListOf<() -> Unit>()
    private fun dp(n: Int) = (n * app.resources.displayMetrics.density).toInt()
    private fun row() = LinearLayout(app).apply { gravity = Gravity.CENTER_VERTICAL }
    private fun text(value: String, size: Float = 14f) = TextView(app).apply {
        text = value
        textSize = size
        setTextColor(colors.text)
        gravity = Gravity.CENTER_VERTICAL
    }
    private fun section(name: String) {
        body.addView(text(name, 13f).apply {
            isAccessibilityHeading = true
            setTextColor(colors.accent)
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            setPadding(0, dp(16), 0, dp(6))
        })
    }
    private fun chip(title: String, action: () -> Unit) = Button(app).apply {
        text = title
        isAllCaps = false
        textSize = 14f
        minWidth = dp(44)
        minHeight = dp(48)
        setPadding(dp(4), 0, dp(4), 0)
        setTextColor(colors.text)
        background = keycap(colors.key, dp(10))
        stateListAnimator = null
        setOnClickListener { action(); updates.forEach { it() } }
    }
    private fun weighted() = LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(2), dp(2), dp(2), dp(2)) }
    private fun step(label: String, value: () -> String, change: (Int) -> Unit) {
        val caption = text("")
        body.addView(row().apply {
            addView(caption, weighted())
            for (sign in listOf(-1, 1)) {
                addView(chip(if (sign < 0) "−" else "+") { change(sign) }.apply {
                    contentDescription = (if (sign < 0) "Reducir " else "Aumentar ") + label.lowercase()
                    textSize = 20f
                }, LinearLayout.LayoutParams(dp(48), -2).apply { marginStart = dp(4) })
            }
        })
        updates.add { caption.text = "$label  ${value()}" }
    }
    private fun toggle(title: String, current: () -> Boolean, change: (Boolean) -> Unit) {
        val checkbox = CheckBox(app).apply {
            text = title
            minHeight = dp(48)
            setTextColor(colors.text)
            buttonTintList = ColorStateList.valueOf(colors.accent)
            setOnClickListener { change(isChecked); updates.forEach { it() } }
        }
        body.addView(checkbox, -1, -2)
        updates.add { checkbox.isChecked = current() }
    }
    init {
        requestWindowFeature(Window.FEATURE_NO_TITLE)
        val root = row().apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(colors.panel)
            setPadding(dp(16), dp(8), dp(16), dp(8))
        }
        root.addView(text("Apariencia", 21f).apply {
            minHeight = dp(40)
            isAccessibilityHeading = true
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        })
        root.addView(ScrollView(app).apply { preferSmoothMotion(); addView(body) }, LinearLayout.LayoutParams(-1, 0, 1f))
        val preview = text("").apply {
            setPadding(dp(12), dp(12), dp(12), dp(12))
            importantForAccessibility = android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        body.addView(preview, -1, -2)
        updates.add {
            preview.apply {
                typeface = draft.typeface(app)
                textSize = draft.size.toFloat()
                setLineSpacing(0f, draft.spacing / 100f)
                setTextColor(draft.palette.text)
                setBackgroundColor(draft.palette.background)
                text = "nebula $ uname -s\nLinux"
            }
        }
        section("Tema")
        Palette.entries.chunked(2).forEach { group ->
            val line = row()
            body.addView(line)
            group.forEach { p ->
                val pick = chip(p.title) { draft = draft.copy(palette = p) }
                line.addView(pick, weighted())
                updates.add {
                    pick.isSelected = draft.palette == p
                    pick.setTextColor(if (pick.isSelected) p.background else p.accent)
                    pick.background = keycap(if (pick.isSelected) p.accent else p.active, dp(10))
                }
            }
        }
        section("Texto y pantalla")
        step("Fuente", { "${draft.size} sp" }) { draft = draft.copy(size = (draft.size + it).coerceIn(10, 26)) }
        step("Interlineado", { "${draft.spacing} %" }) {
            draft = draft.copy(spacing = (draft.spacing + it * 10).coerceIn(100, 160))
        }
        toggle("Noto Sans Mono", { draft.noto }) { draft = draft.copy(noto = it) }
        toggle("Pantalla completa", { draft.immersive }) { draft = draft.copy(immersive = it) }
        section("Barra de teclas")
        body.addView(text("Toca una tecla para quitarla o añadirla al final. Conserva al menos una.", 13f)
            .apply { setTextColor(colors.muted) })
        val sequence = text("", 13f).apply {
            typeface = Typeface.MONOSPACE
            setPadding(0, dp(10), 0, dp(10))
            accessibilityLiveRegion = android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        body.addView(sequence)
        updates.add { sequence.text = draft.keys.joinToString("  ") { it.label } }
        ExtraKey.entries.chunked(if (app.resources.configuration.screenWidthDp >= 520) 6 else 4).forEach { group ->
            val line = row()
            body.addView(line)
            group.forEach { key ->
                val pick = chip(key.label) {
                    val keys = draft.keys
                    if (key !in keys) draft = draft.copy(keys = keys + key)
                    else if (keys.size > 1) draft = draft.copy(keys = keys - key)
                }
                pick.contentDescription = key.description
                line.addView(pick, weighted())
                updates.add {
                    pick.isSelected = key in draft.keys
                    pick.background = keycap(if (pick.isSelected) colors.accent else colors.key, dp(9))
                    pick.setTextColor(if (pick.isSelected) colors.background else colors.muted)
                }
            }
        }
        body.addView(chip("Restablecer ajustes") { draft = Appearance() }, -1, -2)
        root.addView(row().apply {
            setPadding(0, dp(6), 0, 0)
            addView(chip("Cancelar") { dismiss() }, weighted())
            addView(chip("Guardar") { dismiss(); save(draft) }.apply {
                background = keycap(colors.accent, dp(10))
                setTextColor(colors.background)
            }, weighted())
        })
        updates.forEach { it() }
        setContentView(root)
        window?.setBackgroundDrawableResource(android.R.color.transparent)
        window?.setLayout(minOf(dp(520), app.resources.displayMetrics.widthPixels - dp(16)), -1)
    }
}
