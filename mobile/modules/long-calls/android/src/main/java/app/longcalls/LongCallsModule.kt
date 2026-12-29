package app.longcalls

import android.app.Activity
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/** What the app's own screens can do with it. The website asks for each, through the app. */
class LongCallsModule : Module() {
    private val context: Context get() = checkNotNull(appContext.reactContext)
    private val screen: Activity get() = checkNotNull(appContext.currentActivity)

    override fun definition() = ModuleDefinition {
        Name("LongCalls")

        OnCreate { if (Phone.canWatch(context)) Watch.wake(context) }

        AsyncFunction("look") { Phone.look(context) }

        AsyncFunction("start") { site: String, key: String, words: Map<String, String> ->
            Watch.start(context, site, key, words)
        }

        AsyncFunction("stop") { Watch.stop(context) }

        // For ordinary calls the app also asks for READ_PHONE_STATE, as for any other permission.
        AsyncFunction("allowCalls") {
            val roles = context.service<RoleManager>()
            // With a result, because Android asks who wants to know. What they said is looked up later.
            screen.startActivityForResult(roles.createRequestRoleIntent(RoleManager.ROLE_CALL_SCREENING), ASKED)
        }

        AsyncFunction("allowWhatsApp") { Phone.open(screen, Phone.noticeAccess(context)) }

        AsyncFunction("openAppSettings") { Phone.open(screen, listOf(Phone.appSettings(context))) }
    }

    private companion object {
        const val ASKED = 2601
    }
}

internal object Phone {
    /** Only a build with these parts in its manifest has them, from Android 10 on. */
    fun canWatch(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return false
        return try {
            val name = ComponentName(context, WhatsAppCalls::class.java)
            context.packageManager.getServiceInfo(name, PackageManager.MATCH_DISABLED_COMPONENTS)
            true
        } catch (_: PackageManager.NameNotFoundException) {
            false
        }
    }

    /** What Android allows now. Only yes or no, and nothing about any call. */
    fun look(context: Context): Map<String, Boolean> {
        if (!canWatch(context)) return mapOf("there" to false)
        val kept = Kept(context)
        val roles = context.service<RoleManager>()
        val sees = context.checkSelfPermission(android.Manifest.permission.READ_PHONE_STATE)
        val power = context.service<PowerManager>()
        return mapOf(
            "there" to true,
            "on" to kept.isOn,
            "calls" to (roles.isRoleHeld(RoleManager.ROLE_CALL_SCREENING) && sees == PackageManager.PERMISSION_GRANTED),
            "whatsapp" to WhatsAppCalls.isAllowed(context),
            "notices" to Notices(context, kept).canBeSeen(),
            "runs" to power.isIgnoringBatteryOptimizations(context.packageName),
        )
    }

    /** Straight to our own line in that list, where Android can (11 and later). */
    fun noticeAccess(context: Context): List<Intent> {
        val list = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return listOf(list)
        val name = ComponentName(context, WhatsAppCalls::class.java).flattenToString()
        val ours = Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, name)
        return listOf(ours, list)
    }

    fun appSettings(context: Context) =
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null))

    /** The first that this phone knows. Some makers leave out a page. */
    fun open(screen: Activity, pages: List<Intent>) {
        for (page in pages) {
            try {
                return screen.startActivity(page)
            } catch (_: android.content.ActivityNotFoundException) {
                continue
            } catch (_: SecurityException) {
                continue
            }
        }
    }
}
