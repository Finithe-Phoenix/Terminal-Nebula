package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** A snapshot of tab identities, never a search through output or commands. */
internal fun tabPicker(app: Activity, owner: SessionService, appearance: Appearance,
                       select: (Shell) -> Unit): AlertDialog {
    val palette = appearance.palette
    val entries = owner.shells.toList()
    fun dp(n: Int) = (app.resources.displayMetrics.density * n).toInt()
    fun box() = LinearLayout(app).apply { orientation = LinearLayout.VERTICAL }
    fun text(label: String, size: Float, color: Int) = TextView(app).apply {
        text = label
        textSize = size
        setTextColor(color)
        gravity = Gravity.CENTER_VERTICAL
    }
    val body = box().apply {
        setPadding(dp(18), dp(12), dp(18), dp(8))
        setBackgroundColor(palette.panel)
    }
    val title = text("Pestañas · ${entries.size}/$MAX_TABS", 19f, palette.text).apply {
        setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        isAccessibilityHeading = true
    }
    val query = EditText(app).apply {
        hint = "Nombre o número de pestaña"
        setTextColor(palette.text)
        setHintTextColor(palette.muted)
        setSingleLine()
        textSize = 16f
        minHeight = dp(48)
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        imeOptions = EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING or EditorInfo.IME_ACTION_GO
        importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        isSaveEnabled = false
    }
    val results = box()
    val list = ScrollView(app).apply { preferSmoothMotion(); addView(results) }
    val dialog = AlertDialog.Builder(app).setView(body).create()
    fun choose(shell: Shell) {
        dialog.dismiss()
        select(shell)
    }
    val cancel = text("Cancelar", 15f, palette.accent).apply {
        gravity = Gravity.CENTER
        isFocusable = true
        minWidth = dp(92)
        minHeight = dp(48)
        setOnClickListener { dialog.dismiss() }
    }
    body.addView(LinearLayout(app).apply {
        gravity = Gravity.CENTER_VERTICAL
        addView(title, LinearLayout.LayoutParams(0, -2, 1f))
        addView(cancel)
    })
    body.addView(query)
    body.addView(list, LinearLayout.LayoutParams(-1, 0, 1f))
    val empty = text("Sin coincidencias", 15f, palette.muted).apply {
        gravity = Gravity.CENTER
        minHeight = dp(56)
    }
    val rows = entries.map { shell ->
        val active = owner.selected === shell
        val privateTab = shell.mode == TabMode.PRIVATE
        val name = if (privateTab) "Privada" else shell.title.ifBlank { "Shell" }
        val status = when {
            privateTab -> ""
            shell.finished -> "Finalizada"
            shell.unread -> "Actividad"
            shell.last?.pending == true -> "En curso"
            shell.id in owner.panels.ids -> "En pantalla"
            else -> ""
        }
        val row = LinearLayout(app).apply {
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(52)
            setPadding(dp(10), dp(4), dp(10), dp(4))
            if (active) background = GradientDrawable().apply {
                setColor(palette.active)
                cornerRadius = dp(10).toFloat()
            }
            addView(text("#${shell.id}", 14f, palette.accent).apply {
                typeface = Typeface.MONOSPACE
                minWidth = dp(48)
            })
            addView(text(name, 16f, palette.text), LinearLayout.LayoutParams(0, -2, 1f))
            val detail = if (active) "Actual" else status
            if (detail.isNotEmpty()) addView(text(detail, 12f,
                if (active || shell.unread) palette.good else palette.muted))
            contentDescription = "Pestaña ${shell.id} · $name" + if (detail.isEmpty()) "" else " · $detail"
            isSelected = active
            isFocusable = true
            setOnClickListener { choose(shell) }
        }
        results.addView(row)
        Triple(row, name, shell)
    }
    results.addView(empty)
    var candidate: Shell? = null
    fun filter(value: String) {
        val term = value.trim()
        val id = term.removePrefix("#").toIntOrNull()
        candidate = null
        for ((view, name, shell) in rows) {
            val show = if (id != null) shell.id == id else name.contains(term, ignoreCase = true)
            view.visibility = if (show) View.VISIBLE else View.GONE
            if (show && candidate == null) candidate = shell
        }
        empty.visibility = if (candidate == null) View.VISIBLE else View.GONE
        list.scrollTo(0, 0)
    }
    filter("")
    query.addTextChangedListener(object : TextWatcher {
        override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
        override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
        override fun afterTextChanged(s: Editable?) = filter(s.toString())
    })
    query.setOnEditorActionListener { _, action, event ->
        if (action == EditorInfo.IME_ACTION_GO || event?.keyCode == android.view.KeyEvent.KEYCODE_ENTER) {
            if (event == null || event.action == android.view.KeyEvent.ACTION_DOWN) candidate?.let(::choose)
            true
        } else false
    }
    if (entries.any { it.mode == TabMode.PRIVATE }) dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
    dialog.show()
    dialog.window?.apply {
        setBackgroundDrawableResource(android.R.color.transparent)
        setLayout(minOf(dp(500), app.resources.displayMetrics.widthPixels - dp(12)),
            minOf(dp(540), (app.resources.displayMetrics.heightPixels * .8f).toInt()))
        @Suppress("DEPRECATION")
        setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
    }
    query.requestFocus()
    return dialog
}
