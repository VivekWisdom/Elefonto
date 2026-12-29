// Just the shape of what LongCallsModule.kt uses, so that it is compiled here too. The real ones are in
// expo-modules-core, which needs the Android SDK. So this proves its Android calls, not Expo's part.
package expo.modules.kotlin.modules

import android.app.Activity
import android.content.Context

interface AppContext {
    val reactContext: Context?
    val currentActivity: Activity?
}

class ModuleDefinitionData

class ModuleDefinitionBuilder {
    @Suppress("FunctionName", "unused") fun Name(name: String) = Unit
    @Suppress("FunctionName", "unused") fun OnCreate(body: () -> Unit) = Unit
    @Suppress("FunctionName", "unused") fun AsyncFunction(name: String, body: () -> Any?) = Unit
    @Suppress("FunctionName", "unused", "LongParameterList")
    fun <A, B, C> AsyncFunction(name: String, body: (A, B, C) -> Any?) = Unit
}

abstract class Module {
    lateinit var appContext: AppContext
    abstract fun definition(): ModuleDefinitionData
}

@Suppress("FunctionName")
fun Module.ModuleDefinition(body: ModuleDefinitionBuilder.() -> Unit) =
    ModuleDefinitionData().also { ModuleDefinitionBuilder().body() }
