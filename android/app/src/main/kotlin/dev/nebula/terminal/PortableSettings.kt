package dev.nebula.terminal

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** Restore endpoints as editable suggestions only. A draft cannot connect or sign. */
internal data class HostDraft(val name: String, val endpoint: Endpoint) {
    init { require(name.matches(Regex("[\\p{L}\\p{N}][\\p{L}\\p{N} _.\\-]{0,31}"))) }
    fun encode(): String = JSONObject().put("name", name).put("host", endpoint.host)
        .put("user", endpoint.user).put("port", endpoint.port).toString()
    companion object {
        fun read(obj: JSONObject) = HostDraft(obj.getString("name"),
            Endpoint(obj.getString("host"), obj.getInt("port"), obj.getString("user")))
        private fun store(context: Context) = context.getSharedPreferences("ssh-drafts-v1", Context.MODE_PRIVATE)
        fun list(context: Context) = store(context).getStringSet("profiles", emptySet()).orEmpty()
            .map { read(JSONObject(it)) }.sortedBy { it.name }
        @Synchronized
        fun merge(context: Context, add: List<HostDraft>, remove: HostDraft? = null): Boolean {
            val items = (list(context) + add).distinct().filterNot { it == remove }
            return items.size <= 32 && store(context).edit().putStringSet("profiles", items.map { it.encode() }.toSet()).commit()
        }
    }
}

internal data class PortableSettings(val look: Appearance, val drafts: List<HostDraft>) {
    fun encode() = JSONObject().put("palette", look.palette.name).put("size", look.size)
        .put("spacing", look.spacing).put("noto", look.noto).put("immersive", look.immersive)
        .put("keys", JSONArray(look.keys.map { it.name }))
        .put("hosts", JSONArray(drafts.map { JSONObject(it.encode()) }))
    companion object {
        fun fromApp(context: Context, includeSsh: Boolean) = PortableSettings(Appearance.read(context),
            if (includeSsh) SshProfiles(context).list().map { HostDraft(it.name, it.endpoint) } else emptyList())
        fun read(obj: JSONObject): PortableSettings {
            val keys = obj.getJSONArray("keys")
            val hosts = obj.getJSONArray("hosts")
            val look = Appearance(Palette.valueOf(obj.getString("palette")), obj.getInt("size"),
                obj.getInt("spacing"), obj.getBoolean("noto"), obj.getBoolean("immersive"),
                List(keys.length()) { ExtraKey.valueOf(keys.getString(it)) })
            require(look.keys.isNotEmpty() && look.keys.distinct() == look.keys)
            return PortableSettings(look, List(hosts.length()) { HostDraft.read(hosts.getJSONObject(it)) })
        }
    }
}
