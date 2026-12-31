package app.incall

import android.content.Context
import android.media.AudioManager
import android.os.PowerManager
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

/**
 * What Android's own phone app does during a call, and leaves to every other app: the screen goes dark
 * at the ear, so that a cheek presses nothing, and the volume buttons change the call from its first
 * moment on. It keeps nothing and knows nothing about the call.
 */
class InCallModule : Module() {
    private var dark: PowerManager.WakeLock? = null

    override fun definition() = ModuleDefinition {
        Name("InCall")

        // "ear", "loud" or "over"
        AsyncFunction("at") { where: String ->
            if (where == "ear") darken() else lighten()
            appContext.currentActivity?.volumeControlStream =
                if (where == "over") AudioManager.USE_DEFAULT_STREAM_TYPE else AudioManager.STREAM_VOICE_CALL
        }.runOnQueue(Queues.MAIN)

        OnDestroy { lighten() }
    }

    private fun darken() {
        if (dark?.isHeld == true) return
        val power = appContext.reactContext?.getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return
        if (!power.isWakeLockLevelSupported(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK)) return
        dark = power.newWakeLock(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK, "app:in-call").apply {
            setReferenceCounted(false)
            acquire(MOST_MS)
        }
    }

    private fun lighten() {
        // Still at the ear: the screen stays dark until they take the phone away.
        dark?.takeIf { it.isHeld }?.release(PowerManager.RELEASE_FLAG_WAIT_FOR_NO_PROXIMITY)
        dark = null
    }

    private companion object {
        /** No call lasts longer. Should an end ever be missed, the phone is itself again. */
        const val MOST_MS = 4 * 60 * 60 * 1000L
    }
}
