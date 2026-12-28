package app.longcalls

import android.app.Notification
import android.app.NotificationManager
import android.app.Person
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.telecom.Call
import android.telecom.CallScreeningService
import android.telephony.TelephonyManager
import java.util.concurrent.atomic.AtomicReference

/*
 * What Android calls. All of it is off until they switch it on, and each of the first three also needs
 * their own yes in Android's settings.
 */

internal inline fun <reified T : Any> Context.service(): T = checkNotNull(getSystemService(T::class.java))

/** Asked about each call with a number that isn't saved. We always let it through, and only look. */
class CallScreen : CallScreeningService() {
    override fun onScreenCall(details: Call.Details) {
        respondToCall(details, CallResponse.Builder().build()) // first, so that nothing waits for us
        Watch.screened(this, details.handle?.schemeSpecificPart)
    }
}

/** A call was taken, or the phone is free again. Android gives no number with it. */
class PhoneStates : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != TelephonyManager.ACTION_PHONE_STATE_CHANGED) return
        Watch.phoneState(context, intent.getStringExtra(TelephonyManager.EXTRA_STATE), stay())
    }
}

/**
 * Keeps the app going until what this returns is called. Android allows a receiver ten seconds, so it
 * ends by itself before that, and what still waits for the internet goes on for as long as it may.
 */
private fun BroadcastReceiver.stay(): () -> Unit {
    val done = AtomicReference(goAsync())
    val end = { done.getAndSet(null)?.finish() ?: Unit }
    Handler(Looper.getMainLooper()).postDelayed(end, 9_000)
    return end
}

/** The time for the next look has come, and the app may have been closed. */
class LookAgain : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) = Watch.look(context, stay())
}

/** "I'm fine", on the notice. */
class FineButton : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Watch.fine(context, intent.getStringExtra(Notices.CALL) ?: return, stay())
    }
}

/**
 * WhatsApp shows a notice for as long as a call goes on. Of all notices only those of WhatsApp are
 * looked at, of those only calls, and of a call only its title: is it a bare number? While Android
 * keeps this bound, it also keeps the app from being closed.
 */
class WhatsAppCalls : NotificationListenerService() {
    /** The calls shown now, by the key of their notice. */
    private val shown = mutableMapOf<String, Pair<Line, String>>()

    override fun onListenerConnected() {
        shown.clear()
        // One that began while nobody looked.
        activeNotifications?.forEach(::note)
        now = this
        say(late = true)
    }

    override fun onListenerDisconnected() {
        now = null
    }

    override fun onDestroy() {
        now = null
        super.onDestroy()
    }

    override fun onNotificationPosted(notice: StatusBarNotification) {
        if (notice.packageName in APPS && note(notice)) say()
    }

    override fun onNotificationRemoved(notice: StatusBarNotification) {
        if (shown.remove(notice.key) != null) say()
    }

    /** Whether something changed. */
    private fun note(notice: StatusBarNotification): Boolean {
        val line = APPS[notice.packageName] ?: return false
        val title = callIn(notice.notification)
        val before = if (title == null) shown.remove(notice.key) else shown.put(notice.key, line to title)
        return before?.second != title
    }

    fun say(late: Boolean = false) =
        Watch.whatsApp(this, shown.values.groupBy({ it.first }, { it.second }), late)

    /** The title of a call that goes on, or null. One that was missed isn't "ongoing". */
    private fun callIn(notice: Notification): String? {
        val goesOn = notice.flags and Notification.FLAG_ONGOING_EVENT != 0
        if (!goesOn || notice.category != Notification.CATEGORY_CALL) return null
        val title = notice.extras.getCharSequence(Notification.EXTRA_TITLE)
        @Suppress("DEPRECATION")
        val caller = notice.extras.getParcelable<Person>("android.callPerson")?.name
        return (title?.takeIf(CharSequence::isNotBlank) ?: caller)?.toString()
    }

    companion object {
        private val APPS = mapOf(
            "com.whatsapp" to Line.WHATSAPP,
            "com.whatsapp.w4b" to Line.WHATSAPP_BUSINESS,
        )

        /** While Android has it running. Null: nobody sees whether a call goes on. */
        @Volatile
        var now: WhatsAppCalls? = null
            private set

        fun isAllowed(context: Context): Boolean {
            val name = ComponentName(context, WhatsAppCalls::class.java)
            return context.service<NotificationManager>()
                .isNotificationListenerAccessGranted(name)
        }
    }
}
