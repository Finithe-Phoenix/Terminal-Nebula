package dev.nebula.terminal

import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.*
import java.text.DateFormat
import java.util.Date

/** A read-only command browser. Rows cannot execute or reinsert a command. */
internal class CommandDialog(
    private val app: Activity, private val owner: SessionService,
    private val create: (TabMode) -> Unit
) : Dialog(app) {
    private val palette = Appearance.read(app).palette
    private val ink = palette.background
    private val panel = palette.panel
    private val violet = palette.accent
    private val mint = palette.good
    private val muted = palette.muted
    private val danger = palette.danger
    private var entries = emptyList<Entry>()
    private var shown = emptyList<Entry>()
    private var filter = 0
    private var query = ""
    private val filters = mutableListOf<TextView>()
    private val empty = label("Sin comandos guardados", muted, 14)
    private val adapter = Records()
    private fun dp(n: Int) = (n * app.resources.displayMetrics.density).toInt()
    private fun row() = LinearLayout(app).apply { gravity = Gravity.CENTER_VERTICAL }
    private fun weight() = LinearLayout.LayoutParams(0, -2, 1f)
    private fun label(value: String, tint: Int, size: Int) = TextView(app).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(tint)
        gravity = Gravity.CENTER_VERTICAL
    }
    private fun chip(tint: Int) = GradientDrawable().apply {
        setColor(tint)
        cornerRadius = dp(9).toFloat()
    }
    private fun action(value: String, tint: Int, block: () -> Unit) = label(value,tint,14).apply {
        minHeight = dp(46)
        setPadding(dp(4), 0, dp(4), 0)
        gravity = Gravity.CENTER
        isFocusable = true
        setOnClickListener { block() }
    }

    init {
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE)
        window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN or
            WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val body = LinearLayout(app).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(ink)
            setPadding(dp(12), dp(6), dp(12), dp(8))
            isFocusableInTouchMode = true
        }
        body.addView(row().apply {
            addView(label("Comandos", Color.WHITE, 21).apply {
                setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            }, weight())
            addView(action("Borrar", danger) { confirmClear() })
            addView(action("Cerrar", muted) { dismiss() })
        })
        body.addView(row().apply {
            addView(action("+ Con historial", mint) { confirmRecording() }.apply {
                background = chip(panel)
            }, weight())
            addView(action("+ Privada", violet) { dismiss(); create(TabMode.PRIVATE) }, weight())
        })
        body.addView(EditText(app).apply {
            hint = "Buscar comando o carpeta"
            setHintTextColor(muted)
            setTextColor(Color.WHITE)
            textSize = 14f
            isSingleLine = true
            isSaveEnabled = false
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING or EditorInfo.IME_ACTION_SEARCH
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(value: Editable?) {
                    query = value.toString()
                    render()
                }
                override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
                override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            })
        },-1,dp(50))
        body.addView(row().apply {
            for ((i, name) in listOf("Todos", "Errores", "Favoritos").withIndex()) {
                val option = action(name, muted) { filter = i; render() }
                filters.add(option)
                addView(option, weight())
            }
        })
        empty.gravity = Gravity.CENTER
        body.addView(empty, LinearLayout.LayoutParams(-1,0,1f))
        body.addView(ListView(app).apply {
            preferSmoothMotion()
            dividerHeight = dp(1)
            divider = android.graphics.drawable.ColorDrawable(panel)
            adapter = this@CommandDialog.adapter
            emptyView = empty
        }, LinearLayout.LayoutParams(-1,0,1f))
        setContentView(body)
        body.requestFocus()
        setOnShowListener {
            val metrics = app.resources.displayMetrics
            window?.setLayout(minOf(metrics.widthPixels,dp(620)),(metrics.heightPixels*.88).toInt())
            reload()
        }
    }

    private fun reload(change: (CommandLog) -> Unit = {}) {
        owner.loadLog(change) { records ->
            if (isShowing) {
                entries = records
                render()
            }
        }
    }

    private fun render() {
        filters.forEachIndexed { index, label ->
            label.isSelected = index == filter
            label.background = if (label.isSelected) chip(panel) else null
            label.setTextColor(if (label.isSelected) violet else muted)
        }
        shown = entries.filter {
            (filter != 1 || it.result.code > 0) && (filter != 2 || it.favorite) &&
                (it.result.command.contains(query,true) || it.result.directory.contains(query,true))
        }
        empty.text = if (entries.isEmpty()) "Aún no hay comandos guardados.\nAbre una pestaña con historial."
            else "Sin coincidencias"
        adapter.notifyDataSetChanged()
    }

    private fun protectedDialog(builder: AlertDialog.Builder) {
        val dialog = builder.create()
        dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dialog.show()
    }

    private fun confirmRecording() {
        protectedDialog(AlertDialog.Builder(app).setTitle("Guardar comandos")
            .setMessage("Esta nueva pestaña guardará comandos, argumentos, carpeta y resultados en el dispositivo. Pueden incluir secretos. Se conservan los últimos 500 y hasta 100 favoritos. Para datos sensibles usa una pestaña privada.")
            .setNegativeButton("Cancelar",null)
            .setPositiveButton("Abrir") { _, _ -> dismiss(); create(TabMode.RECORDED) })
    }

    private fun confirmClear() {
        protectedDialog(AlertDialog.Builder(app).setTitle("Borrar historial")
            .setMessage("Se eliminarán todos los comandos guardados, incluidos los favoritos.")
            .setNegativeButton("Cancelar",null)
            .setPositiveButton("Eliminar") { _, _ -> reload { it.remove(null) } })
    }

    private fun details(entry: Entry) {
        val r = entry.result
        val format = DateFormat.getDateTimeInstance()
        val time = if (r.started > 0 && r.elapsed >= 0)
            "Inicio  ${format.format(Date(r.started))}\nFin  ${format.format(Date(r.started+r.elapsed))}" else "Hora desconocida"
        protectedDialog(AlertDialog.Builder(app).setTitle(r.detail)
            .setMessage("${r.command}\n\n${r.directory.ifEmpty { "Carpeta desconocida" }}\n\n$time")
            .setNegativeButton("Cerrar",null)
            .setPositiveButton("Eliminar") { _, _ -> reload { it.remove(entry.id) } })
    }

    private inner class Records : BaseAdapter() {
        override fun getCount() = shown.size
        override fun getItem(i: Int) = shown[i]
        override fun getItemId(i: Int) = shown[i].id
        override fun getView(i: Int, recycled: View?, parent: ViewGroup): View {
            val entry = getItem(i)
            val r = entry.result
            val block = recycled as? LinearLayout ?: row().apply {
                addView(LinearLayout(app).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(4),dp(11),0,dp(11))
                    isFocusable = true
                    addView(label("",Color.WHITE,14).apply { typeface = Typeface.MONOSPACE; maxLines = 2 })
                    addView(label("",muted,12))
                }, weight())
                addView(action("", violet) {},dp(48),dp(48))
            }
            val info = block.getChildAt(0) as LinearLayout
            info.setOnClickListener { details(entry) }
            (info.getChildAt(0) as TextView).text = r.command
            (info.getChildAt(1) as TextView).apply {
                text = r.detail
                setTextColor(when { r.code < 0 -> muted; r.code == 0 -> mint; else -> danger })
            }
            (block.getChildAt(1) as TextView).apply {
                text = if (entry.favorite) "★" else "☆"
                textSize = 22f
                contentDescription = if (entry.favorite) "Quitar favorito" else "Guardar favorito"
                setOnClickListener {
                    if (!entry.favorite && entries.count { it.favorite } >= 100) {
                        Toast.makeText(app,"Se alcanzó el límite de favoritos",Toast.LENGTH_SHORT).show()
                    } else reload { it.toggle(entry.id) }
                }
            }
            return block
        }
    }
}
