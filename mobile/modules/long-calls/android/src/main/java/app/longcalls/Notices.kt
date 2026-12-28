package app.longcalls

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri

/** What the one who is on the call sees of it, on this phone. */
internal class Notices(private val context: Context, private val kept: Kept) {
    private val manager = context.service<NotificationManager>()

    /** They have to see each alert as it goes out, so without this none does. */
    fun canBeSeen(): Boolean {
        if (!manager.areNotificationsEnabled()) return false
        val channel = manager.getNotificationChannel(CHANNEL) ?: return true
        return channel.importance != NotificationManager.IMPORTANCE_NONE
    }

    fun wentOut(id: String, told: List<String>) =
        withButton(id, kept.word("alert").replace("{0}", told.joinToString(", ")))

    fun saidFine() = show(kept.word("saidFine")) { setTimeoutAfter(MINUTE) }

    /** The button stays, because it has to be pressed again. */
    fun fineFailed(id: String) = withButton(id, kept.word("failed"))

    private fun withButton(id: String, text: String) = show(text) {
        val press = Intent(context, FineButton::class.java).putExtra(CALL, id)
        // One for all calls, because a new notice takes the place of the one before.
        val fine = PendingIntent.getBroadcast(context, 0, press, FLAGS)
        addAction(Notification.Action.Builder(null, kept.word("fine"), fine).build())
    }

    /** After everything here was cleared, so the words come along. */
    fun stopped(words: Map<String, String>) = show(words.getValue("stopped"), words::getValue) { this }

    fun clear() = manager.cancel(TAG, 1)

    private fun show(
        text: String,
        word: (String) -> String = kept::word,
        more: Notification.Builder.() -> Notification.Builder,
    ) {
        val name = word("title")
        val channel = NotificationChannel(CHANNEL, name, NotificationManager.IMPORTANCE_HIGH)
        manager.createNotificationChannel(channel) // made once; after that only its name can change
        val made = Notification.Builder(context, CHANNEL)
            .setSmallIcon(icon())
            .setContentTitle(name)
            .setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text))
            .setCategory(Notification.CATEGORY_STATUS)
            .setContentIntent(opensTheApp(word("opens")))
            .setAutoCancel(true)
            .more()
            .build()
        manager.notify(TAG, 1, made)
    }

    private fun opensTheApp(address: String): PendingIntent {
        val page = Intent(Intent.ACTION_VIEW, Uri.parse(address)).setPackage(context.packageName)
        return PendingIntent.getActivity(context, 0, page.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), FLAGS)
    }

    private fun icon(): Int {
        val ours = context.resources.getIdentifier(ICON, "drawable", context.packageName)
        return if (ours != 0) ours else android.R.drawable.stat_sys_phone_call
    }

    companion object {
        const val CHANNEL = "long-calls"
        const val CALL = "call"

        /** The one that the ring of our own calls has. Its module copies it into the app. */
        private const val ICON = "expo_callkit_telecom_notification_icon"
        private const val TAG = "long-calls"
        private const val FLAGS = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
    }
}
