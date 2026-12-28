package androidx.test.runner.lifecycle

import android.app.Activity

enum class Stage { PRE_ON_CREATE, CREATED, STARTED, RESUMED, PAUSED, STOPPED, RESTARTED, DESTROYED }

enum class ApplicationStage { PRE_ON_CREATE, CREATED }

interface ActivityLifecycleMonitor {
    fun getLifecycleStageOf(activity: Activity): Stage
}

interface ApplicationLifecycleMonitor

object ActivityLifecycleMonitorRegistry {
    private var monitor: ActivityLifecycleMonitor? = null

    @JvmStatic fun getInstance(): ActivityLifecycleMonitor = checkNotNull(monitor)

    @JvmStatic fun registerInstance(made: ActivityLifecycleMonitor?) {
        monitor = made
    }
}

object ApplicationLifecycleMonitorRegistry {
    @JvmStatic fun registerInstance(@Suppress("unused") made: ApplicationLifecycleMonitor?) = Unit
}
