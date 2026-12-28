// Robolectric needs a few classes of androidx.test, which only Google's Maven has. These do just enough
// for services, receivers and notifications, so the tests also run where that isn't reachable.
package androidx.test.platform.app

import android.app.Instrumentation
import android.os.Bundle

object InstrumentationRegistry {
    private var instrumentation: Instrumentation? = null

    @JvmStatic fun getInstrumentation(): Instrumentation = checkNotNull(instrumentation)

    @JvmStatic fun registerInstance(made: Instrumentation?, @Suppress("unused") given: Bundle?) {
        instrumentation = made
    }
}
