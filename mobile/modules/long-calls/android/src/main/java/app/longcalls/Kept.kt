package app.longcalls

import android.content.Context
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject

/** What stays while the app is closed, in its own storage, which other apps can't read. */
internal class Kept(private val context: Context) {
    private val prefs = context.getSharedPreferences("long-calls", Context.MODE_PRIVATE)

    /** Our server, and what this phone shows it. The key can only do what this module does. */
    val site get() = prefs.getString("site", null)
    val key get() = prefs.getString("key", null)
    val isOn get() = site != null && key != null

    /** What the notices say, as the website wrote it in the language of the screens. */
    fun word(name: String): String = prefs.getString("word:$name", null).orEmpty()

    fun start(site: String, key: String, words: Map<String, String>) {
        prefs.edit().clear().apply {
            putString("site", site)
            putString("key", key)
            words.forEach { (name, text) -> putString("word:$name", text) }
        }.commit()
    }

    fun clear() {
        prefs.edit().clear().commit()
    }

    var call: LongCall?
        get() = read("call")?.let { row ->
            LongCall(
                id = row.getString("id"),
                since = row.getLong("since"),
                next = row.getLong("next"),
                lines = row.getJSONArray("lines").let { all ->
                    List(all.length()) { Line.valueOf(all.getString(it)) }.toSet()
                },
                ended = row.long("ended"),
                told = row.getBoolean("told"),
                shown = row.getInt("shown"),
                fine = row.getBoolean("fine"),
                done = row.getBoolean("done"),
                failed = row.getInt("failed"),
            )
        }
        set(call) = write(
            "call",
            call?.run {
                JSONObject().put("id", id).put("since", since).put("next", next)
                    .put("lines", JSONArray(lines.map { it.name })).putOpt("ended", ended)
                    .put("told", told).put("shown", shown).put("fine", fine).put("done", done)
                    .put("failed", failed)
            },
        )

    var cell: Cell
        get() = read("cell")?.run {
            Cell(getBoolean("talking"), getLong("began"), yes("unsaved"), yes("coming"), getLong("asked"))
        } ?: Cell()
        set(cell) = write(
            "cell",
            JSONObject().put("talking", cell.talking).put("began", cell.began)
                .putOpt("unsaved", cell.unsaved).putOpt("coming", cell.coming).put("asked", cell.asked),
        )

    /** Nothing from before the phone was last started counts: its times are from another count. */
    private fun read(name: String): JSONObject? {
        val row = prefs.getString(name, null)?.let(::JSONObject) ?: return null
        return row.takeIf { it.getInt("start") == starts() }
    }

    private fun write(name: String, row: JSONObject?) {
        prefs.edit().apply {
            if (row == null) remove(name) else putString(name, row.put("start", starts()).toString())
        }.commit()
    }

    private fun starts() = Settings.Global.getInt(context.contentResolver, Settings.Global.BOOT_COUNT, 0)

    private fun JSONObject.long(name: String) = if (has(name)) getLong(name) else null

    private fun JSONObject.yes(name: String) = if (has(name)) getBoolean(name) else null

}
