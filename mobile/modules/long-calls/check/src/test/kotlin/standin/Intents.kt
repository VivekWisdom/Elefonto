package androidx.test.runner.intent

import android.app.Instrumentation
import android.content.Intent

interface IntentStubber {
    fun getActivityResultForIntent(intent: Intent): Instrumentation.ActivityResult?
}

interface IntentMonitor

object IntentStubberRegistry {
    @JvmStatic fun isLoaded() = false

    @JvmStatic fun getInstance(): IntentStubber = error("none")
}

object IntentMonitorRegistry {
    @JvmStatic fun registerInstance(@Suppress("unused") made: IntentMonitor?) = Unit
}
