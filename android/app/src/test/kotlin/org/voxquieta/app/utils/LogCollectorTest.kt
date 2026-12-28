package org.voxquieta.app.utils

import kotlinx.serialization.SerializationException
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import timber.log.Timber

/**
 * Priority int values matching android.util.Log constants (avoid importing android.util.Log
 * in unit tests — the Android stub throws RuntimeException("Stub!") without
 * testOptions { unitTests.isReturnDefaultValues = true }):
 *   VERBOSE=2, DEBUG=3, INFO=4, WARN=5, ERROR=6
 */
class LogCollectorTest {

    @Before
    fun setUp() { LogCollector.clear() }

    @Test
    fun `log stores entry and getLog returns it`() {
        LogCollector.log(3 /* DEBUG */, "TestTag", "Hello world", null)
        val log = LogCollector.getLog()
        assertTrue(log.contains("Hello world"))
        assertTrue(log.contains("TestTag"))
    }

    @Test
    fun `log includes throwable stacktrace`() {
        val ex = RuntimeException("boom")
        LogCollector.log(6 /* ERROR */, "Tag", "Error occurred", ex)
        val log = LogCollector.getLog()
        assertTrue(log.contains("boom"))
    }

    /** Logs through Timber as the app does: Timber puts the raw stack trace into the message. */
    private fun logThroughTimber(error: Throwable): String {
        val tree = LogCollectorTree()
        Timber.plant(tree)
        try {
            Timber.w(error, "attempt %d failed", 1)
        } finally {
            Timber.uproot(tree)
        }
        return LogCollector.getLog()
    }

    @Test
    fun `a JSON decoding error is logged without the JSON it quotes`() {
        val decoding = runCatching {
            Json.decodeFromString(ListSerializer(String.serializer()), """{"q":"private answer"}""")
        }.exceptionOrNull()!!
        assertTrue(decoding is SerializationException)
        assertTrue("the raw message quotes the JSON", decoding.message!!.contains("private answer"))

        listOf(
            decoding,
            RuntimeException("wrapped: ${decoding.message}", decoding),
            RuntimeException("suppressing").apply { addSuppressed(decoding) },
        ).forEach { error ->
            LogCollector.clear()
            val log = logThroughTimber(error)
            assertFalse(log.contains("private answer"))
            assertTrue(log.contains("attempt 1 failed"))
            assertTrue(log.contains(decoding.javaClass.name))
            assertTrue(log.contains("\tat "))
        }
    }

    @Test
    fun `an ordinary error keeps its messages and is logged once`() {
        val log = logThroughTimber(IllegalStateException("boom", RuntimeException("inner")))
        assertTrue(log.contains("attempt 1 failed"))
        assertTrue(log.contains("inner"))
        assertEquals(1, log.split("IllegalStateException: boom").size - 1)
    }

    @Test
    fun `clear empties the log`() {
        LogCollector.log(4 /* INFO */, "Tag", "some message", null)
        LogCollector.clear()
        assertTrue(LogCollector.getLog().isEmpty())
    }

    @Test
    fun `priority characters are correct`() {
        LogCollector.log(2 /* VERBOSE */, "T", "v", null)
        LogCollector.log(3 /* DEBUG */,   "T", "d", null)
        LogCollector.log(4 /* INFO */,    "T", "i", null)
        LogCollector.log(5 /* WARN */,    "T", "w", null)
        LogCollector.log(6 /* ERROR */,   "T", "e", null)
        val log = LogCollector.getLog()
        assertTrue(log.contains("V/T"))
        assertTrue(log.contains("D/T"))
        assertTrue(log.contains("I/T"))
        assertTrue(log.contains("W/T"))
        assertTrue(log.contains("E/T"))
    }

    @Test
    fun `entries capped at 500`() {
        repeat(600) { i ->
            LogCollector.log(3 /* DEBUG */, "T", "msg $i", null)
        }
        // Should not exceed 500 entries; getLog() lines should be <= 500
        val lines = LogCollector.getLog().lines().filter { it.isNotBlank() }
        assertTrue("Expected <= 500 lines but got ${lines.size}", lines.size <= 500)
    }
}
