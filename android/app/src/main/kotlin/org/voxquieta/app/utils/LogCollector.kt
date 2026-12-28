package org.voxquieta.app.utils

import kotlinx.serialization.SerializationException
import java.util.concurrent.CopyOnWriteArrayList

/**
 * Pure-Kotlin in-memory log ring-buffer.
 *
 * Keeps the last [maxEntries] log lines so they can be exported for bug reports.
 * Deliberately has no dependency on Timber or android.util.Log so it is safe
 * to use in JVM unit tests without testOptions.unitTests.returnDefaultValues.
 *
 * [LogCollectorTree] feeds it; [org.voxquieta.app.VoxQuietaApp.onCreate] plants that tree.
 *
 * Priority int values match android.util.Log constants:
 *   VERBOSE=2, DEBUG=3, INFO=4, WARN=5, ERROR=6
 */
object LogCollector {

    private const val maxEntries = 500
    private val entries = CopyOnWriteArrayList<String>()

    fun log(priority: Int, tag: String?, message: String, t: Throwable?) {
        val priorityChar = when (priority) {
            2    -> 'V' // VERBOSE
            3    -> 'D' // DEBUG
            4    -> 'I' // INFO
            5    -> 'W' // WARN
            6    -> 'E' // ERROR
            else -> '?'
        }
        // Timber has already appended the raw stack trace to the message; [describe] replaces it.
        val text = if (t == null) message else message.removeSuffix(t.stackTraceToString()).trimEnd()
        val line = "$priorityChar/${tag ?: "App"}: $text" +
            (t?.let { "\n${describe(it)}" } ?: "")
        if (entries.size >= maxEntries) entries.removeAt(0)
        entries.add(line)
    }

    /**
     * The stack trace, without exception messages when JSON decoding failed: those messages quote the
     * JSON, which can be answer text, and bug reports send this log (BITB-532).
     */
    private fun describe(t: Throwable): String {
        val related = linkedSetOf<Throwable>()
        val pending = ArrayDeque(listOf(t))
        while (pending.isNotEmpty()) {
            val next = pending.removeFirst()
            if (related.add(next)) pending += listOfNotNull(next.cause) + next.suppressed
        }
        if (related.none { it is SerializationException }) return t.stackTraceToString()
        return related.joinToString("\nRelated: ") { error ->
            (listOf(error.javaClass.name) + error.stackTrace.map { "\tat $it" }).joinToString("\n")
        }
    }

    fun getLog(): String = entries.joinToString("\n")

    fun clear() { entries.clear() }
}
