package dev.nebula.terminal

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.view.View

// Android votes for a refresh rate while this view draws. Leave the
// actual rate and idle downshift to the system and the user's power mode.
internal fun View.preferSmoothMotion() {
    if (Build.VERSION.SDK_INT >= 35) requestedFrameRate = View.REQUESTED_FRAME_RATE_CATEGORY_HIGH
}

internal enum class Palette(
    val title: String, ink: String, panel: String, key: String, active: String,
    accent: String, foreground: String
) {
    VIOLET("Violeta", "#0D0E1B", "#17192B", "#24263D", "#332B56", "#C3AEFF", "#EEF0FF"),
    BLUE("Azul", "#081423", "#0E2035", "#16304B", "#153F62", "#88D8FF", "#E1F4FF"),
    GREEN("Verde", "#061713", "#0D241E", "#16362E", "#114736", "#71F2B8", "#DEFEEE"),
    AMOLED("AMOLED", "#000000", "#090909", "#202023", "#303039", "#E5DDFF", "#FFFFFF");

    val background = Color.parseColor(ink)
    val panel = Color.parseColor(panel)
    val key = Color.parseColor(key)
    val active = Color.parseColor(active)
    val accent = Color.parseColor(accent)
    val text = Color.parseColor(foreground)
    val good = Color.parseColor("#70EDC6")
    val danger = Color.parseColor("#FFA4AB")
    val muted = Color.parseColor("#BCC5D9")
}

internal enum class ExtraKey(val label: String, val description: String, val code: String = "") {
    ESC("ESC","Escape","\u001b"),
    TAB("TAB","Tabulador","\t"),
    BREAK("^C","Control C, interrumpir","\u0003"),
    EOF("^D","Control D, fin de entrada","\u0004"),
    LEFT("←","Flecha izquierda"), UP("↑","Flecha arriba"),
    DOWN("↓","Flecha abajo"), RIGHT("→","Flecha derecha"),
    PASTE("Pegar","Pegar con confirmación"),
    HOME("Inicio","Inicio de línea","\u0001"),
    END("Fin","Fin de línea","\u0005"),
    CLEAR("^L","Control L, limpiar","\u000c"),
    STOP("^Z","Control Z, suspender","\u001a"),
    SEARCH("^R","Control R, buscar","\u0012"),
    DELETE("Supr","Suprimir","\u001b[3~"),
    SLASH("/","Barra","/"), PIPE("|","Tubería","|"),
    DASH("-","Guion","-"), TILDE("~","Virgulilla","~"),
    KEYBOARD("IME","Mostrar teclado"),
    ZOOM_OUT("A−","Reducir fuente"), ZOOM_IN("A+","Ampliar fuente");

    companion object {
        val defaults = listOf(ESC,TAB,BREAK,EOF,LEFT,UP,DOWN,RIGHT,PASTE,SLASH,PIPE,TILDE,HOME,END,CLEAR)
    }
}

internal data class Appearance(
    val palette: Palette = Palette.VIOLET,
    val size: Int = 14,
    val spacing: Int = 120,
    val noto: Boolean = false,
    val immersive: Boolean = false,
    val keys: List<ExtraKey> = ExtraKey.defaults
) {
    fun save(context: Context) {
        context.getSharedPreferences("appearance", Context.MODE_PRIVATE).edit()
            .putString("palette",palette.name).putInt("size",size).putInt("spacing",spacing)
            .putBoolean("noto",noto).putBoolean("immersive",immersive)
            .putString("keys", keys.joinToString(",") { it.name }).apply()
    }

    fun typeface(context: Context): Typeface {
        if (!noto) return Typeface.MONOSPACE
        return bundled ?: Typeface.createFromAsset(context.assets, "NotoSansMono-Regular.ttf").also { bundled = it }
    }

    companion object {
        private var bundled: Typeface? = null
        fun read(context: Context): Appearance {
            val data = context.getSharedPreferences("appearance",Context.MODE_PRIVATE)
            val palette = Palette.entries.find { it.name == data.getString("palette", null) } ?: Palette.VIOLET
            val keys = data.getString("keys",null)?.split(',')?.mapNotNull { name ->
                ExtraKey.entries.find { it.name == name }
            }?.distinct().orEmpty().ifEmpty { ExtraKey.defaults }
            return Appearance(palette, data.getInt("size",14).coerceIn(10,26),
                data.getInt("spacing",120).coerceIn(100,160), data.getBoolean("noto",false),
                data.getBoolean("immersive",false), keys)
        }
    }
}
