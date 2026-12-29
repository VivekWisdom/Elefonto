package app.longcalls

/*
 * When a call is long. Only plain Kotlin here, so that every case can be tested without a phone.
 * Times are in milliseconds since the phone was started, which no change of the clock can move.
 */

const val MINUTE = 60_000L

/** The same three as in `core/long_call.py`, which says why. A test compares them. */
const val FIRST = 20 * MINUTE
const val AGAIN = 45 * MINUTE
const val THEN = 30 * MINUTE

/** Whoever rings again within this goes on with the same call: some hang up and dial once more. */
const val BREAK = 2 * MINUTE

/** A notice can go and come back at once, as from "ringing" to "taken". Only then is it over. */
const val SETTLES = 15_000L

/** After a call is over, how long it is still worth saying that it was a long one. */
const val WORTH_SAYING = 60 * MINUTE

/** The server drops a call after a day, and takes no longer one. */
const val LONGEST = 24 * 60 * MINUTE

/** Where someone who isn't saved is being talked to. It stays on this phone. */
enum class Line { PHONE, WHATSAPP, WHATSAPP_BUSINESS }

/** All that is kept of a call, on this phone only: no name and no number. */
data class LongCall(
    /** Made up, so that the server can tell two calls apart. */
    val id: String,
    val since: Long,
    /** When the server is to hear of it next. */
    val next: Long,
    val lines: Set<Line>,
    val ended: Long? = null,
    /** The server knows of it. */
    val told: Boolean = false,
    /** How many alerts were shown on this phone. */
    val shown: Int = 0,
    /** They said that they are fine, so nobody hears more of this call. */
    val fine: Boolean = false,
    /** There is nothing more to say, unless they ring again at once. */
    val done: Boolean = false,
    /** How often we couldn't say it. */
    val failed: Int = 0,
)

/** What the server is told: how long, and whether it is over. Nothing else exists to be told. */
data class Word(val minutes: Int, val over: Boolean)

object Rule {
    fun began(call: LongCall?, line: Line, now: Long, newId: () -> String): LongCall {
        val ended = call?.ended
        if (call == null || (ended != null && now - ended > BREAK)) {
            return LongCall(newId(), since = now, next = now + FIRST, lines = setOf(line))
        }
        if (ended == null) return call.copy(lines = call.lines + line)
        // The family may have heard that it is over.
        val next = if (call.told) now else maxOf(call.since + FIRST, now)
        return call.copy(lines = setOf(line), ended = null, done = call.fine, next = next, failed = 0)
    }

    fun ended(call: LongCall?, line: Line, now: Long): LongCall? {
        if (call == null || line !in call.lines) return call
        val left = call.lines - line
        if (left.isNotEmpty()) return call.copy(lines = left)
        return call.copy(lines = left, ended = now, next = now + SETTLES, failed = 0)
    }

    /**
     * It is over, and we don't know since when: Android didn't say, or the app was closed. If nobody
     * was told, nobody will be, because the call may have been a short one.
     */
    fun lost(call: LongCall?, line: Line, now: Long): LongCall? =
        ended(call, line, now)?.takeIf { it.told || it.ended == null }

    /** What to say now, if anything. */
    fun word(call: LongCall, now: Long): Word? {
        if (call.done || now < call.next) return null
        val lasted = (call.ended ?: now) - call.since
        if (lasted < FIRST || lasted > LONGEST) return null
        if (call.ended != null && now - call.ended > WORTH_SAYING) return null
        return Word((lasted / MINUTE).toInt(), over = call.ended != null)
    }

    /** The server heard it. `alerts`: how many went out so far. None means that nobody is told. */
    fun said(call: LongCall, word: Word, now: Long, alerts: Int, fine: Boolean): LongCall {
        var next = AGAIN
        while (call.since + next <= now) next += THEN
        val done = word.over || fine || alerts == 0
        return call.copy(told = alerts > 0, next = call.since + next, fine = fine, done = done, failed = 0)
    }

    /** No internet, or no answer. Later each time, and at least every ten minutes. */
    fun failed(call: LongCall, now: Long): LongCall {
        val wait = minOf(1L shl minOf(call.failed, 4), 10L)
        return call.copy(next = now + wait * MINUTE, failed = call.failed + 1)
    }

    /** When to look again. Null: there is nothing to look for. */
    fun wakeAt(call: LongCall, now: Long): Long? {
        if (call.done) return null
        val spent = (call.ended ?: now) - call.since
        if (spent > LONGEST) return null
        if (call.ended != null && (spent < FIRST || now - call.ended > WORTH_SAYING)) return null
        return call.next
    }
}

/**
 * The ordinary phone. Android asks us about a number before it rings (`screened`), and says apart from
 * that when a call is taken and when the phone is free again. It never says which call it means.
 */
data class Cell(
    val talking: Boolean = false,
    val began: Long = 0,
    /** Whether this call is with someone who isn't saved. Null: Android didn't ask us about it. */
    val unsaved: Boolean? = null,
    /** The same for a call that rings or is being dialled. */
    val coming: Boolean? = null,
    val asked: Long = 0,
) {
    val counts get() = talking && unsaved == true

    fun screened(isUnsaved: Boolean, now: Long): Cell = when {
        !talking -> copy(coming = isUnsaved, asked = now)
        // Someone dialled: then the call can begin a moment before we are asked.
        unsaved == null && now - began < ASKED_LATE -> copy(unsaved = isUnsaved)
        // A second call. Android doesn't say which of the two they go on with, so the first one stays.
        else -> this
    }

    fun taken(now: Long): Cell = when {
        talking -> this
        else -> Cell(talking = true, began = now, unsaved = coming.takeIf { now - asked < RINGS })
    }

    fun free() = Cell()

    private companion object {
        const val ASKED_LATE = 15_000L
        const val RINGS = 3 * MINUTE
    }
}

object Title {
    // Marks for the direction of writing, which WhatsApp puts around numbers.
    private val unseen = Regex("[\\p{Cf}\\p{Z}\\s]")
    private val number = Regex("\\+?[\\p{Nd}().\\-\\u2010-\\u2015]+")

    /**
     * Whether a call's title is a bare number, or a name that WhatsApp marks with "~" because it isn't
     * saved. For a call with several people: all of them. In doubt no: then nobody hears of it.
     */
    fun isUnsaved(title: String): Boolean {
        val each = title.split(',', '&').map { it.replace(unseen, "") }.filter { it.isNotEmpty() }
        return each.isNotEmpty() && each.all { it.startsWith("~") || isNumber(it) }
    }

    /** One that could be looked up. */
    fun numberIn(title: String): String? = title.replace(unseen, "").takeIf(::isNumber)

    private fun isNumber(text: String) = number.matches(text) && !isShort(text)

    /** 112, 1930, a company's short number: nobody is warned of those. */
    fun isShort(phone: String) = phone.count(Char::isDigit) < 7
}
