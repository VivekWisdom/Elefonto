package app.longcalls

import android.Manifest
import android.app.Application
import android.app.Notification
import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.Bundle
import android.os.Looper
import android.provider.Settings
import android.telecom.Call
import android.telecom.ParcelableCall
import android.telephony.TelephonyManager
import com.android.internal.telecom.ICallScreeningAdapter
import com.android.internal.telecom.ICallScreeningService
import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.time.Duration
import java.util.concurrent.CopyOnWriteArrayList
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ServiceController
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlarmManager
import org.robolectric.shadows.ShadowContentResolver

private const val STRANGER = "+999 98765 43210"
private const val SAVED = "+999 11111 22222"

/** Made-up calls against the real code of Android 15, with a server on this computer. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], manifest = Config.NONE)
class WatchTest {
    private val app: Application = RuntimeEnvironment.getApplication()
    private val phone = app.service<TelephonyManager>()
    private val heard = CopyOnWriteArrayList<Triple<String, String, String>>() // path, key, body
    private var answer: (String) -> Pair<Int, String> = { path -> if (path.endsWith("/fine")) 204 to "" else 200 to ONE }
    private val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
    private val whatsApp: ServiceController<WhatsAppCalls> = Robolectric.buildService(WhatsAppCalls::class.java)

    @Before fun begin() {
        ShadowAlarmManager.setAutoSchedule(true)
        server.createContext("/") { ask ->
            val body = ask.requestBody.reader().readText()
            heard += Triple(ask.requestURI.path, ask.requestHeaders.getFirst("Authorization"), body)
            val (code, text) = answer(ask.requestURI.path)
            ask.sendResponseHeaders(code, if (text.isEmpty()) -1 else text.length.toLong())
            ask.responseBody.use { it.write(text.toByteArray()) }
        }
        server.start()
        for ((part, action) in listOf(
            PhoneStates() to TelephonyManager.ACTION_PHONE_STATE_CHANGED,
            LookAgain() to "none",
            FineButton() to "none",
        )) app.registerReceiver(part as BroadcastReceiver, IntentFilter(action), 0x2)
        for (part in listOf(CallScreen::class.java, WhatsAppCalls::class.java)) {
            val info = ServiceInfo().apply { packageName = app.packageName; name = part.name }
            shadowOf(app.packageManager).addOrUpdateService(info)
        }
        val people = Robolectric.buildContentProvider(People::class.java).create("com.android.contacts").get()
        ShadowContentResolver.registerProviderInternal("com.android.contacts", people)
        shadowOf(app).grantPermissions(Manifest.permission.READ_PHONE_STATE, Manifest.permission.READ_CONTACTS)
        start()
        whatsApp.create()
        whatsApp.get().onListenerConnected()
        settle()
    }

    @After fun end() {
        whatsApp.get().onListenerDisconnected()
        Watch.stop(app)
        server.stop(0)
    }

    private fun start() = Watch.start(app, "http://127.0.0.1:${server.address.port}", "a-key", WORDS)

    /** Until everything that was asked for is done, on both threads. */
    private fun settle() = repeat(4) {
        shadowOf(Looper.getMainLooper()).idle()
        Watch.settle {}
    }

    private fun wait(minutes: Int) = repeat(minutes * 2) {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(30))
        settle()
    }

    private fun words() = heard.filter { it.first.endsWith("/word") }.map { JSONObject(it.third) }

    private fun lengths() = words().map { it.getInt("minutes") to it.getBoolean("over") }

    /** As Android does it: over the binder, from another thread. */
    private fun rings(number: String?, dialled: Boolean = false): Boolean {
        var allowed = false
        val call = ParcelableCall.ParcelableCallBuilder().setId("1").setState(Call.STATE_RINGING)
            .setHandle(number?.let { Uri.fromParts("tel", it, null) }).setExtras(Bundle())
            .setCannedSmsResponses(emptyList()).setConferenceableCallIds(emptyList()).setChildCallIds(emptyList())
            .setCallDirection(if (dialled) Call.Details.DIRECTION_OUTGOING else Call.Details.DIRECTION_INCOMING)
            .createParcelableCall()
        val adapter = object : ICallScreeningAdapter.Stub() {
            override fun onScreeningResponse(
                id: String?, name: ComponentName?, response: android.telecom.CallScreeningService.ParcelableCallResponse?,
            ) {
                // Android has none for a call that they dial.
                allowed = response?.toCallResponse()?.run {
                    !disallowCall && !rejectCall && !silenceCall && !skipCallLog && !skipNotification
                } ?: dialled
            }
        }
        val service = Robolectric.buildService(CallScreen::class.java).create().get()
        val binder = service.onBind(Intent("android.telecom.CallScreeningService"))
        ICallScreeningService.Stub.asInterface(binder).screenCall(adapter, call)
        settle()
        return allowed
    }

    private fun state(state: String, code: Int) {
        shadowOf(phone).setCallState(code)
        app.sendBroadcast(
            Intent(TelephonyManager.ACTION_PHONE_STATE_CHANGED).putExtra(TelephonyManager.EXTRA_STATE, state),
        )
        settle()
    }

    private fun taken() = state(TelephonyManager.EXTRA_STATE_OFFHOOK, TelephonyManager.CALL_STATE_OFFHOOK)

    private fun hungUp() = state(TelephonyManager.EXTRA_STATE_IDLE, TelephonyManager.CALL_STATE_IDLE)

    private fun notice(title: String, category: String? = Notification.CATEGORY_CALL, ongoing: Boolean = true) =
        Notification.Builder(app, "any").setContentTitle(title).setContentText("Secret words")
            .setCategory(category).setOngoing(ongoing).build()

    private var notices = 0

    private fun shows(made: Notification, app: String = "com.whatsapp"): String {
        val service = whatsApp.get()
        val key = shadowOf(service).addActiveNotification(app, ++notices, made)
        service.onNotificationPosted(service.activeNotifications.single { it.key == key })
        settle()
        return key
    }

    private fun goes(key: String) {
        val service = whatsApp.get()
        val gone = service.activeNotifications.single { it.key == key }
        service.cancelNotification(key)
        service.onNotificationRemoved(gone)
        settle()
    }

    private fun onScreen(): List<Notification> =
        shadowOf(app.service<NotificationManager>()).allNotifications

    private fun Notification.text() = extras.getCharSequence(Notification.EXTRA_TEXT).toString()

    // --- ordinary calls

    @Test fun `a long call with a number that isn't saved is told, and nothing but its length`() {
        assertTrue(rings(STRANGER))
        taken()
        wait(19)
        assertTrue(heard.isEmpty())
        wait(2)
        val (path, key, body) = heard.single()
        assertEquals("/api/long-calls/word", path)
        assertEquals("Bearer a-key", key)
        val word = JSONObject(body)
        assertEquals(setOf("call", "minutes", "over"), word.keys().asSequence().toSet())
        assertEquals(20, word.getInt("minutes"))
        // The number is nowhere: not in what was sent, and not in what stays on the phone.
        val stays = app.getSharedPreferences("long-calls", 0).all.toString()
        for (part in listOf("98765", "43210", "9999876543210")) {
            assertFalse(body.contains(part))
            assertFalse(stays, stays.contains(part))
        }
        wait(30)
        hungUp()
        wait(1)
        assertEquals(listOf(20 to false, 45 to false, 51 to true), lengths())
        assertEquals(1, words().map { it.getString("call") }.toSet().size)
        wait(120)
        assertEquals(3, heard.size)
    }

    @Test fun `someone who is saved, a short number and a short call are left alone`() {
        for (number in listOf(SAVED, "112", "1930")) {
            assertTrue(rings(number))
            taken()
            wait(50)
            hungUp()
            wait(5)
        }
        rings(STRANGER)
        taken()
        wait(15)
        hungUp()
        wait(60)
        rings(STRANGER) // and one that nobody answers
        hungUp()
        wait(60)
        assertTrue(heard.isEmpty())
    }

    @Test fun `a hidden number and one that they dial count too`() {
        rings(null)
        taken()
        wait(21)
        hungUp()
        wait(5)
        assertEquals(listOf(20 to false, 21 to true), lengths())
        taken()
        rings(STRANGER, dialled = true)
        wait(21)
        assertEquals(20 to false, lengths().last())
    }

    @Test fun `without the right to see contacts Android asks only about strangers`() {
        shadowOf(app).denyPermissions(Manifest.permission.READ_CONTACTS)
        rings(STRANGER)
        taken()
        wait(21)
        assertEquals(listOf(20 to false), lengths())
    }

    @Test fun `if the contacts can't be read nobody is told`() {
        People.broken = true
        try {
            rings(STRANGER)
            taken()
            wait(30)
        } finally {
            People.broken = false
        }
        assertTrue(heard.isEmpty())
    }

    @Test fun `an end that we never heard of is noticed before anyone is told`() {
        rings(STRANGER)
        taken()
        wait(5)
        shadowOf(phone).setCallState(TelephonyManager.CALL_STATE_IDLE) // without a broadcast
        wait(60)
        assertTrue(heard.isEmpty())
    }

    // --- WhatsApp

    @Test fun `a long WhatsApp call with a bare number is told`() {
        val key = shows(notice(STRANGER))
        wait(46)
        goes(key)
        wait(1)
        assertEquals(listOf(20 to false, 45 to false, 46 to true), lengths())
        val stays = app.getSharedPreferences("long-calls", 0).all.toString()
        assertFalse(stays.contains("43210") || stays.contains("Secret"))
    }

    @Test fun `nothing else in the notices counts`() {
        shows(notice("Mummy"))
        shows(notice(SAVED)) // WhatsApp can't see the contacts, but we can
        shows(notice(STRANGER, category = Notification.CATEGORY_MESSAGE))
        shows(notice(STRANGER, category = "missed_call", ongoing = false))
        shows(notice(STRANGER, ongoing = false))
        shows(notice(STRANGER), app = "com.example.other")
        wait(50)
        assertTrue(heard.isEmpty())
        assertNull(Kept(app).call)
    }

    @Test fun `from ringing to taken it stays one call`() {
        val ringing = shows(notice(STRANGER))
        goes(ringing)
        shows(notice(STRANGER))
        wait(46)
        assertEquals(listOf(20 to false, 45 to false), lengths())
        assertEquals(1, words().map { it.getString("call") }.toSet().size)
    }

    @Test fun `if the phone closed the app, it goes on with the same call once it is back`() {
        shows(notice(STRANGER))
        wait(21)
        whatsApp.get().onListenerDisconnected()
        wait(30) // nobody can see whether it goes on, so nothing is said
        assertEquals(listOf(20 to false), lengths())
        whatsApp.get().onListenerConnected()
        settle()
        wait(11)
        assertEquals(2, lengths().size)
        assertTrue(lengths().last().first in 51..62 && !lengths().last().second)
        assertEquals(1, words().map { it.getString("call") }.toSet().size)
    }

    @Test fun `a call that ended while the app was closed is no long one`() {
        val key = shows(notice(STRANGER))
        wait(5)
        whatsApp.get().onListenerDisconnected()
        whatsApp.get().cancelNotification(key)
        wait(20)
        whatsApp.get().onListenerConnected()
        settle()
        wait(30)
        assertTrue(heard.isEmpty())
        assertNull(Kept(app).call)
    }

    // --- what they see themselves

    @Test fun `they see the alert as it goes out, and one press says that they are fine`() {
        rings(STRANGER)
        taken()
        wait(21)
        val shown = onScreen().single()
        assertEquals("Told: Didi.", shown.text())
        assertEquals("I am fine", shown.actions.single().title)
        shown.actions.single().actionIntent.send()
        settle()
        val id = words().single().getString("call")
        assertEquals("/api/long-calls/$id/fine", heard.last().first)
        assertEquals("Told them.", onScreen().single().text())
        wait(60)
        hungUp()
        wait(5)
        assertEquals(2, heard.size)
    }

    @Test fun `each alert is shown once`() {
        rings(STRANGER)
        taken()
        wait(21)
        app.service<NotificationManager>().cancelAll()
        wait(23)
        assertTrue(onScreen().isEmpty())
        answer = { 200 to ONE.replace("\"alerts\":1", "\"alerts\":2") }
        wait(2)
        assertEquals(1, onScreen().size)
        app.service<NotificationManager>().cancelAll()
        wait(40)
        assertTrue(onScreen().isEmpty())
    }

    @Test fun `without notices no alert goes out`() {
        shadowOf(app.service<NotificationManager>()).setNotificationsEnabled(false)
        rings(STRANGER)
        taken()
        wait(40)
        assertTrue(heard.isEmpty())
        shadowOf(app.service<NotificationManager>()).setNotificationsEnabled(true)
        wait(11)
        assertEquals(1, heard.size)
    }

    @Test fun `without an answer the button stays`() {
        rings(STRANGER)
        taken()
        wait(21)
        answer = { 500 to "" }
        onScreen().single().actions.single().actionIntent.send()
        settle()
        assertEquals("Again.", onScreen().single().text())
        answer = { 204 to "" }
        onScreen().single().actions.single().actionIntent.send()
        settle()
        assertEquals("Told them.", onScreen().single().text())
    }

    // --- the server, and the switch

    @Test fun `without internet it is said later, with the length of then`() {
        answer = { 503 to "" }
        rings(STRANGER)
        taken()
        wait(25)
        assertTrue(heard.size >= 2 && onScreen().isEmpty())
        answer = { 200 to ONE }
        hungUp()
        wait(1)
        assertEquals(25 to true, lengths().last())
        assertEquals(1, onScreen().size)
        assertEquals(1, words().map { it.getString("call") }.toSet().size)
    }

    @Test fun `once the server has switched it off nothing goes on, and they hear of it`() {
        answer = { 401 to "" }
        shows(notice(STRANGER))
        wait(21)
        assertEquals("Stopped.", onScreen().single().text())
        assertFalse(Kept(app).isOn)
        wait(60)
        assertEquals(1, heard.size)
        assertTrue(app.getSharedPreferences("long-calls", 0).all.isEmpty())
        assertEquals(PackageManager.COMPONENT_ENABLED_STATE_DEFAULT, enabled())
    }

    private fun enabled() =
        app.packageManager.getComponentEnabledSetting(ComponentName(app, WhatsAppCalls::class.java))

    @Test fun `while it is off nothing is looked at`() {
        assertEquals(PackageManager.COMPONENT_ENABLED_STATE_ENABLED, enabled())
        Watch.stop(app)
        rings(STRANGER)
        taken()
        shows(notice(STRANGER))
        wait(50)
        assertTrue(heard.isEmpty())
        assertTrue(app.getSharedPreferences("long-calls", 0).all.isEmpty())
        // Switched on again in the middle of a call.
        start()
        wait(21)
        assertEquals(listOf(20 to false), lengths())
    }

    @Test fun `nothing from before the phone was started again counts`() {
        rings(STRANGER)
        taken()
        wait(15)
        Settings.Global.putInt(app.contentResolver, Settings.Global.BOOT_COUNT, 7)
        assertNull(Kept(app).call)
        wait(30)
        assertTrue(heard.isEmpty())
    }

    @Test fun `what the screens learn is only what is allowed`() {
        shadowOf(app.service<NotificationManager>())
            .setNotificationListenerAccessGranted(ComponentName(app, WhatsAppCalls::class.java), true)
        val found = Phone.look(app)
        assertEquals(setOf("there", "on", "calls", "whatsapp", "notices", "runs"), found.keys)
        assertTrue(found["there"]!! && found["on"]!! && found["whatsapp"]!! && found["notices"]!!)
        assertFalse(found["calls"]!!) // nobody gave us the role
    }

    private companion object {
        const val ONE = """{"told":["Didi"],"alerts":1,"fine":false}"""
        val WORDS = mapOf(
            "title" to "Long call", "alert" to "Told: {0}.", "fine" to "I am fine", "saidFine" to "Told them.",
            "failed" to "Again.", "stopped" to "Stopped.", "opens" to "example://long-calls",
        )
    }
}

/** The phone's contacts: one of them is saved. */
class People : ContentProvider() {
    override fun onCreate() = true

    override fun query(
        uri: Uri, columns: Array<String>?, where: String?, values: Array<String>?, order: String?,
    ): Cursor {
        check(!broken)
        return MatrixCursor(arrayOf("_id")).apply {
            if (uri.lastPathSegment!!.filter(Char::isDigit) == SAVED.filter(Char::isDigit)) addRow(arrayOf(1))
        }
    }

    override fun getType(uri: Uri): String? = null
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, where: String?, values: Array<String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, where: String?, more: Array<String>?) = 0

    companion object {
        var broken = false
    }
}
