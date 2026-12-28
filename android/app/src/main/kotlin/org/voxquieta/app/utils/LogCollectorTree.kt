package org.voxquieta.app.utils

import timber.log.Timber

/** Forwards every Timber call to [LogCollector]. Planted in all builds, so bug reports have logs. */
class LogCollectorTree : Timber.Tree() {
    override fun log(priority: Int, tag: String?, message: String, t: Throwable?) {
        LogCollector.log(priority, tag, message, t)
    }
}
