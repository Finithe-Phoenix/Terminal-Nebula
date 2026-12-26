package dev.nebula.terminal

import android.app.Application
import kotlin.concurrent.thread

open class NebulaApplication : Application() {
    private var started = false
    internal open fun keyRadius(radius: Int) = radius
    internal open fun layoutReady(service: Long, opening: Long, opened: Long, loaded: Long,
                                  count: Int, previousExit: Int?) {}

    // Called from MainActivity on the UI thread. Only read packaged tools
    // here. The PTY still verifies readiness before publishing any links.
    internal open fun prepareTools() {
        if (started) return
        started = true
        val libraries = applicationInfo.nativeLibraryDir
        thread(name = "nebula-tools") {
            try {
                NativeBridge().preflight(libraries)
            } catch (_: Exception) {
                // Opening the first PTY will retry if verification never ran.
            } catch (_: LinkageError) {
                // Shell startup owns error reporting for the native library.
            }
        }
    }
}
