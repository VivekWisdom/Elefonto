package app.longcalls

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONException
import org.json.JSONObject

internal sealed interface Answer {
    /** `told`: by the names they gave them. `alerts`: how many went out about this call so far. */
    data class Heard(val told: List<String>, val alerts: Int, val fine: Boolean) : Answer

    /** Switched off, signed out, or another phone took over. */
    data object SwitchedOff : Answer

    /** The server won't take it, so saying it again wouldn't help. */
    data object Refused : Answer

    data object NoAnswer : Answer
}

/** The only code here that sends anything, and all that it sends. */
internal class Server(private val site: String, private val key: String) {
    fun say(id: String, word: Word): Answer {
        val body = JSONObject().put("call", id).put("minutes", word.minutes).put("over", word.over)
        return post("word", body)
    }

    fun fine(id: String): Answer = post("$id/fine", null)

    private fun post(path: String, body: JSONObject?): Answer {
        var open: HttpURLConnection? = null
        return try {
            val request = URL("$site/api/long-calls/$path").openConnection() as HttpURLConnection
            open = request
            request.requestMethod = "POST"
            request.connectTimeout = WAITS
            request.readTimeout = WAITS
            request.instanceFollowRedirects = false // the key goes to no other address
            request.setRequestProperty("Authorization", "Bearer $key")
            request.setRequestProperty("Content-Type", "application/json")
            request.doOutput = true
            request.outputStream.use { it.write((body?.toString() ?: "").toByteArray()) }
            when (request.responseCode) {
                200 -> heard(request.inputStream.bufferedReader().use { it.readText() })
                204 -> Answer.Heard(emptyList(), 0, fine = true)
                401 -> Answer.SwitchedOff
                in 400..499 -> Answer.Refused
                else -> Answer.NoAnswer
            }
        } catch (_: IOException) {
            Answer.NoAnswer
        } catch (_: JSONException) {
            Answer.NoAnswer
        } finally {
            open?.disconnect()
        }
    }

    private fun heard(text: String) = JSONObject(text).run {
        val told = getJSONArray("told")
        Answer.Heard(List(told.length(), told::getString), getInt("alerts"), getBoolean("fine"))
    }

    private companion object {
        const val WAITS = 8_000 // Android gives a receiver ten seconds, and most answers take one
    }
}
