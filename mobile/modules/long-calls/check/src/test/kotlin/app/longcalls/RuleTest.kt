package app.longcalls

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

private const val START = 1_000_000L

private fun at(minutes: Number) = START + (minutes.toDouble() * MINUTE).toLong()

class RuleTest {
    private var made = 0
    private val newId = { "call-${++made}" }

    private fun begin(before: LongCall? = null, minutes: Number = 0, line: Line = Line.PHONE) =
        Rule.began(before, line, at(minutes), newId)

    private fun LongCall.end(minutes: Number, line: Line = Line.PHONE) = Rule.ended(this, line, at(minutes))!!

    private fun LongCall.said(minutes: Number, alerts: Int = 1, fine: Boolean = false) =
        Rule.said(this, Rule.word(this, at(minutes))!!, at(minutes), alerts, fine)

    @Test fun `a call of nineteen minutes is nobody's business`() {
        val call = begin()
        for (minutes in listOf(0, 1, 10, 19, 19.9)) assertNull(Rule.word(call, at(minutes)))
        val over = call.end(19.9)
        for (minutes in listOf(19.9, 20.5, 25, 60)) assertNull(Rule.word(over, at(minutes)))
        assertNull(Rule.wakeAt(over, at(20.5)))
    }

    @Test fun `it speaks up after 20 and 45 minutes, and then every half hour`() {
        var call = begin()
        val said = mutableListOf<Int>()
        for (minutes in 0..200) {
            val word = Rule.word(call, at(minutes)) ?: continue
            assertEquals(Word(minutes, over = false), word)
            said += minutes
            call = Rule.said(call, word, at(minutes), alerts = 2, fine = false)
            assertTrue(Rule.wakeAt(call, at(minutes))!! > at(minutes))
        }
        assertEquals(listOf(20, 45, 75, 105, 135, 165, 195), said)
        assertEquals(1, made)
    }

    @Test fun `a late alarm says how long it is by then, and only once`() {
        val call = begin().said(50)
        assertNull(Rule.word(call, at(51)))
        assertEquals(at(75), Rule.wakeAt(call, at(51)))
    }

    @Test fun `the end is said once, a moment later`() {
        val over = begin().said(20).end(33)
        assertNull(Rule.word(over, at(33.1)))
        val word = Rule.word(over, at(33.5))
        assertEquals(Word(33, over = true), word)
        assertNull(Rule.word(Rule.said(over, word!!, at(33.5), 1, false), at(34)))
    }

    @Test fun `a notice that goes and comes back at once is no end`() {
        val back = begin(begin().said(20).end(21), 21.1)
        assertEquals(false, Rule.word(back, at(21.3))?.over)
        assertEquals(1, made)
    }

    @Test fun `ringing again at once goes on with the same call`() {
        val again = begin(begin().end(12), 13.5)
        assertEquals(1, made)
        assertNull(Rule.word(again, at(19)))
        assertEquals(Word(20, false), Rule.word(again, at(20)))
        // Later than two minutes it is a new one.
        assertNull(Rule.word(begin(begin().end(12), 14.5), at(33)))
        assertEquals(3, made)
    }

    @Test fun `a call that goes on after its end was said is said again`() {
        val over = begin().said(20).end(30).said(30.5)
        assertNull(Rule.wakeAt(over, at(30.5)))
        assertEquals(Word(31, false), Rule.word(begin(over, 31), at(31)))
    }

    @Test fun `fine is fine, also when they ring again at once`() {
        val fine = begin().said(20, fine = true)
        assertNull(Rule.word(fine, at(45)))
        assertNull(Rule.word(fine.end(50), at(51)))
        assertNull(Rule.word(begin(fine.end(50), 51), at(80)))
        // The next call is another one.
        assertEquals(Word(20, false), Rule.word(begin(fine.end(50), 60), at(80)))
    }

    @Test fun `with nobody to tell it asks no more`() {
        val call = begin().said(20, alerts = 0)
        assertNull(Rule.word(call, at(45)))
        assertNull(Rule.word(call.end(50), at(51)))
    }

    @Test fun `without internet it tries later and later, and says what is true by then`() {
        var call = begin()
        val tried = mutableListOf<Int>()
        for (minutes in 0..60) {
            Rule.word(call, at(minutes)) ?: continue
            tried += minutes
            call = Rule.failed(call, at(minutes))
        }
        assertEquals(listOf(20, 21, 23, 27, 35, 45, 55), tried)
        assertEquals(Word(58, true), Rule.word(call.end(58), at(59)))
        // An hour after the end it is no news any more.
        assertNull(Rule.word(call.end(58), at(119)))
        assertNull(Rule.wakeAt(call.end(58), at(119)))
    }

    @Test fun `an end that nobody saw makes no long call of a short one`() {
        assertNull(Rule.lost(begin(), Line.PHONE, at(40)))
        assertEquals(at(40), Rule.lost(begin().said(20), Line.PHONE, at(40))!!.ended)
        assertEquals(setOf(Line.WHATSAPP), Rule.lost(begin(begin(), 5, Line.WHATSAPP), Line.PHONE, at(40))!!.lines)
    }

    @Test fun `on two lines at once it is one call, until both are over`() {
        val both = begin(begin(), 5, Line.WHATSAPP)
        assertEquals(1, made)
        assertNull(both.end(10).ended)
        assertEquals(at(12), both.end(10).end(12, Line.WHATSAPP).ended)
    }

    @Test fun `after a day it says no more`() {
        assertNull(Rule.word(begin(), at(24 * 60 + 1)))
        assertNull(Rule.wakeAt(begin(), at(24 * 60 + 1)))
    }
}

class CellTest {
    private val idle = Cell()

    @Test fun `someone who isn't saved rings, and is answered`() {
        val ringing = idle.screened(true, at(0))
        assertFalse(ringing.counts)
        assertTrue(ringing.taken(at(0.5)).counts)
        assertFalse(ringing.taken(at(0.5)).free().counts)
    }

    @Test fun `a call that Android didn't ask about is with someone who is saved`() {
        assertFalse(idle.taken(at(0)).counts)
        assertFalse(idle.screened(false, at(0)).taken(at(0.2)).counts)
    }

    @Test fun `a missed call says nothing about the next one`() {
        assertFalse(idle.screened(true, at(0)).free().taken(at(1)).counts)
        assertFalse(idle.screened(true, at(0)).taken(at(5)).counts) // also if we never heard of its end
    }

    @Test fun `Android may ask about a dialled number a moment after it dials`() {
        assertTrue(idle.taken(at(0)).screened(true, at(0.05)).counts)
        assertFalse(idle.taken(at(0)).screened(false, at(0.05)).counts)
    }

    @Test fun `a second call changes nothing about the first`() {
        val stranger = idle.screened(true, at(0)).taken(at(0.2))
        assertTrue(stranger.screened(false, at(5)).taken(at(5.1)).counts)
        val saved = idle.taken(at(0))
        assertFalse(saved.screened(true, at(5)).taken(at(5.1)).counts)
    }
}

class TitleTest {
    @Test fun `bare numbers and names with a tilde aren't saved`() {
        for (title in listOf(
            "+999 98765 43210", "+99998765‑43210", "\u200e+999 98765 43210\u200e", "\u202a+999\u00a098765\u00a043210\u202c",
            "(040) 555-01234", "~Officer", "~ Someone", "+999 98765 43210, +999 98765 43211", "+९९९ ९८७६५ ४३२१०",
        )) assertTrue(title, Title.isUnsaved(title))
    }

    @Test fun `names, short numbers and anything unclear are left alone`() {
        for (title in listOf(
            "Mummy", "मम्मी", "Ravi 2", "Dr. Rao 98765", "Family", "", " ", "112", "1930", "WhatsApp",
            "Mummy, +999 98765 43210", "Ongoing voice call", "Flat 98765 43210 B",
        )) assertFalse(title, Title.isUnsaved(title))
    }
}
