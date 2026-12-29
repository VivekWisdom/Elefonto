package app.longcalls

import android.Manifest
import android.app.AlarmManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.provider.ContactsContract.PhoneLookup
import android.service.notification.NotificationListenerService
import android.telephony.TelephonyManager
import java.util.UUID
import java.util.concurrent.Executors

/**
 * Puts together what Android tells us, what the rule says, and the server. Everything here happens in
 * turn on one thread, because Android calls the services and receivers whenever it likes.
 */
internal object Watch {
    /** Nothing of ours runs before they have switched it on: these are off in the manifest. */
    val parts = listOf(
        CallScreen::class.java,
        PhoneStates::class.java,
        WhatsAppCalls::class.java,
    )
    private val work = Executors.newSingleThreadExecutor()
    private var alarm: AlarmManager.OnAlarmListener? = null

    /** `then` always runs, also when it is switched off or something breaks. */
    private fun inTurn(context: Context, then: () -> Unit = {}, what: Watching.() -> Unit) {
        val app = context.applicationContext
        val awake = app.service<PowerManager>()
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "long-calls:look")
        awake.acquire(AT_MOST)
        work.execute {
            try {
                val kept = Kept(app)
                if (kept.isOn) Watching(app, kept).what()
            } finally {
                if (awake.isHeld) awake.release()
                then()
            }
        }
    }

    fun start(context: Context, site: String, key: String, words: Map<String, String>) = settle {
        Kept(context).start(site, key, words)
        allow(context, true)
        WhatsAppCalls.now?.say(late = true) // a call that goes on already
    }

    fun stop(context: Context) = settle { end(context.applicationContext) }

    private fun end(context: Context) {
        Notices(context, Kept(context)).clear()
        Kept(context).clear()
        setAlarm(context, null)
        allow(context, false)
    }

    private fun allow(context: Context, on: Boolean) {
        val state = if (on) PackageManager.COMPONENT_ENABLED_STATE_ENABLED
        else PackageManager.COMPONENT_ENABLED_STATE_DEFAULT
        for (part in parts) {
            val name = ComponentName(context, part)
            context.packageManager.setComponentEnabledSetting(name, state, PackageManager.DONT_KILL_APP)
        }
    }

    /** Waits until everything before it is done, and gives what it finds. */
    fun <T> settle(what: () -> T): T = work.submit(what).get()

    /** Android is about to put through a call, in either direction. */
    fun screened(context: Context, phone: String?) = inTurn(context) {
        // A hidden number is nobody's we know. Short ones are 112 and the like.
        val unsaved = phone == null || !(Title.isShort(phone) || isSaved(phone))
        cell { screened(unsaved, now) }
    }

    fun phoneState(context: Context, state: String?, then: () -> Unit) = inTurn(context, then) {
        when (state) {
            TelephonyManager.EXTRA_STATE_OFFHOOK -> cell { taken(now) }
            TelephonyManager.EXTRA_STATE_IDLE -> cell { free() }
        }
    }

    /**
     * The titles of the calls that WhatsApp shows now, by where they are. None is kept. `late`: nobody
     * looked for a while before this.
     */
    fun whatsApp(context: Context, titles: Map<Line, List<String>>, late: Boolean) = inTurn(context) {
        for (line in listOf(Line.WHATSAPP, Line.WHATSAPP_BUSINESS)) {
            val unsaved = titles[line].orEmpty().any { title ->
                Title.isUnsaved(title) && Title.numberIn(title)?.let(::isSaved) != true
            }
            goesOn(line, unsaved, late)
        }
        look()
    }

    fun look(context: Context, then: () -> Unit = {}) = inTurn(context, then) { look() }

    fun fine(context: Context, id: String, then: () -> Unit) = inTurn(context, then) { sayFine(id) }

    /** The app was opened, perhaps after the phone had closed it for good. */
    fun wake(context: Context) = inTurn(context) {
        bindAgain()
        look()
    }

    private class Watching(val context: Context, val kept: Kept) {
        val now = SystemClock.elapsedRealtime()
        val notices = Notices(context, kept)

        fun cell(change: Cell.() -> Cell) {
            val cell = kept.cell.change()
            kept.cell = cell
            goesOn(Line.PHONE, cell.counts)
            look()
        }

        fun goesOn(line: Line, on: Boolean, late: Boolean = false) {
            val call = kept.call
            val had = call != null && line in call.lines
            if (on && !had) kept.call = Rule.began(call, line, now) { UUID.randomUUID().toString() }
            if (!on && had) kept.call = if (late) Rule.lost(call, line, now) else Rule.ended(call, line, now)
        }

        fun look() {
            checkAgain()
            var call = kept.call
            val word = call?.let { Rule.word(it, now) }
            if (call != null && word != null) {
                call = say(call, word)
                if (!kept.isOn) return
                kept.call = call
            }
            setAlarm(context, call?.let { Rule.wakeAt(it, now) })
        }

        /** Android may not have told us of an end, and nobody may hear of a call that is over. */
        private fun checkAgain() {
            if (kept.call?.lines?.contains(Line.PHONE) == true && !isTalking()) {
                kept.cell = Cell()
                goesOn(Line.PHONE, false, late = true)
            }
        }

        private fun say(call: LongCall, word: Word): LongCall? {
            val onWhatsApp = call.lines.any { it != Line.PHONE }
            if (onWhatsApp && WhatsAppCalls.now == null) {
                bindAgain() // nobody can tell us now whether it goes on
                return if (call.failed < GIVES_UP) Rule.failed(call, now) else null
            }
            if (!notices.canBeSeen()) return Rule.failed(call, now)
            return when (val answer = Server(kept.site!!, kept.key!!).say(call.id, word)) {
                is Answer.Heard -> {
                    val seen = answer.alerts <= call.shown || answer.fine
                    if (!seen) notices.wentOut(call.id, answer.told)
                    Rule.said(call, word, now, answer.alerts, answer.fine)
                        .copy(shown = maxOf(call.shown, answer.alerts))
                }
                Answer.SwitchedOff -> null.also { switchedOff() }
                Answer.Refused -> call.copy(done = true)
                Answer.NoAnswer -> Rule.failed(call, now)
            }
        }

        fun sayFine(id: String) {
            when (Server(kept.site!!, kept.key!!).fine(id)) {
                is Answer.Heard, Answer.Refused -> {
                    kept.call = kept.call?.run { if (this.id == id) copy(fine = true, done = true) else this }
                    notices.saidFine()
                }
                Answer.SwitchedOff -> switchedOff()
                Answer.NoAnswer -> notices.fineFailed(id)
            }
            look()
        }

        /** By the server, so they have to hear that nothing watches any more. */
        private fun switchedOff() {
            val words = listOf("title", "stopped", "opens").associateWith(kept::word)
            end(context)
            Notices(context, kept).stopped(words)
        }

        /**
         * Without the right to read contacts, Android itself asks us only about numbers that aren't
         * saved. If looking fails, it counts as saved: better no alert than a wrong one.
         */
        fun isSaved(phone: String): Boolean {
            if (context.checkSelfPermission(Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
                return false
            }
            val where = Uri.withAppendedPath(PhoneLookup.CONTENT_FILTER_URI, Uri.encode(phone))
            return try {
                context.contentResolver.query(where, arrayOf(PhoneLookup._ID), null, null, null)
                    ?.use { it.count > 0 } ?: true
            } catch (_: RuntimeException) {
                true
            }
        }

        private fun isTalking(): Boolean = try {
            @Suppress("DEPRECATION") // the newer one is only for one SIM card at a time
            context.service<TelephonyManager>().callState != TelephonyManager.CALL_STATE_IDLE
        } catch (_: SecurityException) {
            false
        }

        fun bindAgain() {
            if (WhatsAppCalls.now != null || !WhatsAppCalls.isAllowed(context)) return
            NotificationListenerService.requestRebind(ComponentName(context, WhatsAppCalls::class.java))
        }
    }

    /**
     * Two alarms, because Android lets nobody have an exact one that also starts a closed app, unless
     * they allow it in the settings. The first starts the app, and can come some minutes late. The
     * second is exact, and lasts as long as the app isn't closed: watching WhatsApp keeps it open.
     */
    private fun setAlarm(context: Context, at: Long?) {
        val alarms = context.service<AlarmManager>()
        val look = Intent(context, LookAgain::class.java)
        val later = PendingIntent.getBroadcast(context, 0, look, PendingIntent.FLAG_IMMUTABLE)
        alarm?.let(alarms::cancel)
        alarm = null
        if (at == null) return alarms.cancel(later)
        alarms.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, later)
        val exact = AlarmManager.OnAlarmListener { look(context) }
        alarm = exact
        val main = Handler(Looper.getMainLooper())
        try {
            alarms.setExact(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, "long-calls", exact, main)
        } catch (_: SecurityException) {
            // As Android's documentation has it, one with a listener needs no permission.
        }
    }

    private const val AT_MOST = 30_000L
    private const val GIVES_UP = 6
}
