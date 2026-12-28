package org.voxquieta.app.streaming

import org.voxquieta.app.data.streaming.toChunkFlow
import org.voxquieta.app.utils.LogCollector
import org.voxquieta.app.utils.LogCollectorTree
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import timber.log.Timber

@OptIn(ExperimentalCoroutinesApi::class)
class EventSourceParserTest {

    @Before
    fun setUp() {
        // Plant a no-op Timber tree so Timber.w() calls in the parser don't throw
        // "Must plant a tree before using Timber" in JVM unit tests.
        if (Timber.treeCount == 0) {
            Timber.plant(object : Timber.Tree() {
                override fun log(priority: Int, tag: String?, message: String, t: Throwable?) = Unit
            })
        }
    }

    // ── Helpers ───────────────────────────────────────────────────────────────

    private fun bodyOf(text: String) =
        text.toResponseBody("text/event-stream".toMediaType())

    // ── Test cases ────────────────────────────────────────────────────────────

    /**
     * 1. Normal chunk — a well-formed data line emits a StreamChunkDto with the
     *    expected text and done=false.
     */
    @Test
    fun `well-formed data line emits StreamChunkDto`() = runTest {
        val body = bodyOf("data: {\"content\":\"hello\",\"done\":false}\n")

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("hello", chunks[0].content)
        assertFalse(chunks[0].done)
    }

    /**
     * 2. [DONE] sentinel — the flow terminates and emits nothing after it.
     */
    @Test
    fun `DONE sentinel terminates the flow`() = runTest {
        val body = bodyOf(
            "data: {\"content\":\"part1\",\"done\":false}\n" +
                "data: [DONE]\n" +
                "data: {\"content\":\"part2\",\"done\":false}\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        // Only the line before [DONE] should be emitted.
        assertEquals(1, chunks.size)
        assertEquals("part1", chunks[0].content)
    }

    /**
     * 3. done=true in JSON — the flow terminates after emitting that chunk.
     */
    @Test
    fun `done=true in JSON terminates the flow after emitting that chunk`() = runTest {
        val body = bodyOf(
            "data: {\"content\":\"final\",\"done\":true}\n" +
                "data: {\"content\":\"after\",\"done\":false}\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        // The done=true chunk is emitted, but nothing after it.
        assertEquals(1, chunks.size)
        assertEquals("final", chunks[0].content)
        assertTrue(chunks[0].done)
    }

    /**
     * 4. Malformed JSON — a data line with invalid JSON is skipped gracefully;
     *    the flow does NOT throw and continues to emit subsequent valid lines.
     */
    @Test
    fun `malformed JSON line is skipped and flow continues`() = runTest {
        val body = bodyOf(
            "data: {not valid json}\n" +
                "data: {\"content\":\"after malformed\",\"done\":false}\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        // Should not throw
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("after malformed", chunks[0].content)
    }

    /**
     * 5. Non-data lines — lines without a "data:" prefix are ignored entirely.
     */
    @Test
    fun `non-data lines are ignored`() = runTest {
        val body = bodyOf(
            "event: ping\n" +
                ": keep-alive comment\n" +
                "\n" +
                "data: {\"content\":\"real\",\"done\":false}\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("real", chunks[0].content)
    }

    /**
     * 6. Multiple sequential chunks — two valid data lines are both emitted in order.
     */
    @Test
    fun `multiple sequential valid chunks are emitted in order`() = runTest {
        val body = bodyOf(
            "data: {\"content\":\"first\",\"done\":false}\n" +
                "data: {\"content\":\"second\",\"done\":false}\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(2, chunks.size)
        assertEquals("first", chunks[0].content)
        assertEquals("second", chunks[1].content)
    }

    /**
     * 7. Empty body — an empty ResponseBody completes the flow without emitting
     *    anything and without throwing.
     */
    @Test
    fun `empty body completes flow without emitting anything`() = runTest {
        val body = bodyOf("")

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertTrue(chunks.isEmpty())
    }

    // ── GAP-002: metadata event tests ─────────────────────────────────────────

    /**
     * 8. Metadata event — a data line with type=metadata emits a StreamChunkDto
     *    with the message_id and model fields populated and empty content.
     */
    @Test
    fun `metadata event is parsed and emitted with messageId and model`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc-123","provider":"ollama","model":"llama3.2","detected_translation":"kjv"}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("metadata", chunks[0].type)
        assertEquals("abc-123", chunks[0].messageId)
        assertEquals("llama3.2", chunks[0].model)
        assertEquals("", chunks[0].content)
        assertFalse(chunks[0].done)
    }

    /**
     * 9. Metadata event followed by content chunks — both are emitted in order.
     *    The metadata chunk has type="metadata" and the content chunk has type="content".
     */
    @Test
    fun `metadata event followed by content chunks emits both in order`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"msg-001","model":"llama3.2"}""" + "\n" +
                """data: {"type":"content","content":"Hello","done":false}""" + "\n" +
                """data: {"type":"content","content":" world","done":true}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(3, chunks.size)
        assertEquals("metadata", chunks[0].type)
        assertEquals("msg-001", chunks[0].messageId)
        assertEquals("", chunks[0].content)
        assertEquals("Hello", chunks[1].content)
        assertEquals(" world", chunks[2].content)
        assertTrue(chunks[2].done)
    }

    /**
     * 10. Metadata event with scripture_context verses — verses are extracted and included
     *     in the emitted StreamChunkDto.
     */
    @Test
    fun `metadata event with scripture_context verses emits StreamChunkDto with parsed verses`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc","model":"llama3","detected_translation":"kjv","scripture_context":{"query":"love","verses":[{"book":"John","chapter":3,"verse":16,"text":"For God so loved...","translation":"kjv","localized_book":null}],"passages":[]}}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("metadata", chunks[0].type)
        assertEquals(1, chunks[0].verses.size)
        assertEquals("John", chunks[0].verses[0].book)
        assertEquals(3, chunks[0].verses[0].chapter)
        assertEquals(16, chunks[0].verses[0].verse)
    }

    /**
     * 11. Metadata event with localized_book in scripture_context verses — localized book
     *     name is included in the parsed VerseDto.
     */
    @Test
    fun `metadata event verses include localized_book when present`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc","model":"llama3","scripture_context":{"query":"love","verses":[{"book":"John","chapter":3,"verse":16,"text":"For God so loved...","translation":"kjv","localized_book":"Иоанна"}],"passages":[]}}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("Иоанна", chunks[0].verses[0].localizedBook)
    }

    /**
     * 12. Metadata event without scripture_context — emits chunk with empty verses list.
     */
    @Test
    fun `metadata event without scripture_context emits empty verses list`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc","model":"llama3"}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertTrue(chunks[0].verses.isEmpty())
    }

    /**
     * 13. Typed content chunk — a chunk with type="content" is treated as a
     *     regular content chunk.
     */
    @Test
    fun `typed content chunk is treated as a regular content chunk`() = runTest {
        val body = bodyOf(
            """data: {"type":"content","content":"typed hello","done":false}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("typed hello", chunks[0].content)
        assertFalse(chunks[0].done)
    }

    /**
     * 14. Metadata event with language_suggestion — the field is extracted and populated
     *     on the emitted StreamChunkDto.
     */
    @Test
    fun `metadata event with language_suggestion populates languageSuggestion field`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc","model":"llama3","language_suggestion":"de"}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("metadata", chunks[0].type)
        assertEquals("de", chunks[0].languageSuggestion)
    }

    /**
     * 15. Metadata event without language_suggestion — the field is null on the emitted chunk.
     */
    @Test
    fun `metadata event without language_suggestion yields null languageSuggestion`() = runTest {
        val body = bodyOf(
            """data: {"type":"metadata","message_id":"abc","model":"llama3"}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertNull(chunks[0].languageSuggestion)
    }

    /**
     * 16. Completion event with resolved_verses — both the string citations and the
     *     resolved verse objects (with text) are parsed onto the chunk.
     */
    @Test
    fun `completion event parses verses_cited and resolved_verses`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","verses_cited":["John 14:27"],"resolved_verses":[{"book":"John","chapter":14,"verse":27,"text":"Peace I leave with you...","translation":"kjv"}]}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("completion", chunks[0].type)
        assertEquals(listOf("John 14:27"), chunks[0].versesCited)
        assertEquals(1, chunks[0].resolvedVerses.size)
        assertEquals("John", chunks[0].resolvedVerses[0].book)
        assertEquals(27, chunks[0].resolvedVerses[0].verse)
    }

    /**
     * 17. Completion event with corrected_message — the authoritative corrected body
     *     and the corrections list are parsed onto the chunk.
     */
    @Test
    fun `completion event parses corrected_message and corrections`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","verses_cited":["Isaiah 41:10"],""" +
                """"corrected_message":"Do not fear, for I am with you.",""" +
                """"corrections":[{"reference":"Isaiah 41:10","reason":"fabricated"}]}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("Do not fear, for I am with you.", chunks[0].correctedMessage)
        assertEquals(1, chunks[0].corrections.size)
        assertEquals("Isaiah 41:10", chunks[0].corrections[0].reference)
        assertEquals("fabricated", chunks[0].corrections[0].reason)
    }

    /**
     * 18. Completion event without corrected_message — the field stays null so the
     *     streamed text is left untouched.
     */
    @Test
    fun `completion event without corrected_message leaves it null`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","verses_cited":["John 3:16"]}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertNull(chunks[0].correctedMessage)
        assertTrue(chunks[0].corrections.isEmpty())
    }

    // ── BITB-149: follow_ups parsing ───────────────────────────────────────────

    /**
     * 19. Completion event with follow_ups — the suggested follow-up questions
     *     are parsed onto the chunk.
     */
    @Test
    fun `completion event parses follow_ups`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","follow_ups":["a","b"]}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals(listOf("a", "b"), chunks[0].followUps)
    }

    /**
     * 20. Completion event with no follow_ups key — defaults to an empty list
     *     (older backend / suppressed suggestions).
     */
    @Test
    fun `completion event without follow_ups key defaults to empty list`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","verses_cited":["John 3:16"]}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertTrue(chunks[0].followUps.isEmpty())
    }

    /**
     * 21. Completion event with follow_ups: null — degrades to an empty list
     *     without crashing, mirroring how resolved_verses/versesCited degrade.
     */
    @Test
    fun `completion event with follow_ups null degrades to empty list`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","follow_ups":null}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        // Should not throw.
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertTrue(chunks[0].followUps.isEmpty())
    }

    /**
     * A bad chunk is answer text, and bug reports send the log, so the log must not carry it.
     */
    @Test
    fun `malformed chunk is logged without its text`() = runTest {
        val tree = object : Timber.Tree() {
            val lines = mutableListOf<String>()
            override fun log(priority: Int, tag: String?, message: String, t: Throwable?) {
                lines.add(message + (t?.stackTraceToString() ?: ""))
            }
        }
        Timber.plant(tree)
        try {
            bodyOf("data: {\"content\":\"private answer\n").toChunkFlow().collect { }
        } finally {
            Timber.uproot(tree)
        }

        assertTrue(tree.lines.any { it.contains("failed to parse chunk") })
        assertFalse(tree.lines.any { it.contains("private answer") })
    }

    /**
     * The same for each field that is decoded on its own, through the log that bug reports send.
     */
    @Test
    fun `undecodable fields never put their text in the bug report log`() = runTest {
        val bad = """{"q":"private answer"}"""
        val events = mapOf(
            "verses_cited" to """{"type":"completion","verses_cited":$bad}""",
            "resolved_verses" to """{"type":"completion","resolved_verses":$bad}""",
            "corrections" to """{"type":"completion","corrections":$bad}""",
            "follow_ups" to """{"type":"completion","follow_ups":$bad}""",
            "scripture_context.verses" to """{"type":"metadata","scripture_context":{"verses":$bad}}""",
        )
        val tree = LogCollectorTree()
        Timber.plant(tree)
        try {
            events.forEach { (field, event) ->
                LogCollector.clear()
                bodyOf("data: $event\n").toChunkFlow().collect { }
                val log = LogCollector.getLog()
                assertTrue(field, log.contains("failed to parse $field"))
                assertFalse(field, log.contains("private answer"))
            }
        } finally {
            Timber.uproot(tree)
        }
    }

    /**
     * 22. Completion event with a malformed (non-array) follow_ups value — degrades
     *     to an empty list without crashing the flow.
     */
    @Test
    fun `completion event with malformed follow_ups degrades to empty list without crashing`() = runTest {
        val body = bodyOf(
            """data: {"type":"completion","follow_ups":5}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        // Should not throw.
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertTrue(chunks[0].followUps.isEmpty())
    }

    // ── BITB-255: crisis_resources ────────────────────────────────────────────

    @Test
    fun `crisis_resources event is parsed into a chunk with the resources`() = runTest {
        val body = bodyOf(
            "data: ${org.voxquieta.app.testing.CRISIS_EVENT_JSON}\n" +
                """data: {"type":"metadata","message_id":"m1","model":"x"}""" + "\n" +
                "data: [DONE]\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        // The card is the FIRST event, ahead of metadata.
        assertEquals(listOf("crisis_resources", "metadata"), chunks.map { it.type })
        val card = chunks[0].crisisResources!!
        assertEquals("self_harm", card.kind)
        assertEquals("IT", card.country)
        assertEquals("112", card.emergency?.number)
        assertEquals(2, card.lines.size)
        assertEquals("Telefono Amico", card.lines[0].name)
        assertEquals("+39 02 2327 2327", card.lines[0].phone)
        assertEquals(listOf("AT", "IT", "US"), card.availableCountries)
    }

    @Test
    fun `crisis_resources with null emergency and no lines still parses`() = runTest {
        val body = bodyOf(
            """data: {"type":"crisis_resources","resources":{"kind":"threat_to_others","country":null,""" +
                """"country_source":"none","emergency":null,"lines":[],""" +
                """"international_url":"https://findahelpline.com","available_countries":[]}}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertNull(chunks[0].crisisResources!!.emergency)
        assertEquals("threat_to_others", chunks[0].crisisResources!!.kind)
    }

    @Test
    fun `missing null or undecodable crisis_resources emit an empty card and later events still arrive`() = runTest {
        // BITB-433: the server relies on the card, so an unreadable payload must still show it.
        val body = bodyOf(
            """data: {"type":"crisis_resources","resources":"oops"}""" + "\n" +
                """data: {"type":"crisis_resources","resources":{"emergency":{"nope":1},"lines":5}}""" + "\n" +
                """data: {"type":"crisis_resources"}""" + "\n" +
                """data: {"type":"crisis_resources","resources":null}""" + "\n" +
                """data: {"content":"still here","done":false}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        // Must not throw and must not stop the stream.
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(5, chunks.size)
        chunks.take(4).forEach {
            assertEquals("crisis_resources", it.type)
            assertEquals(org.voxquieta.app.data.remote.models.CrisisResourcesDto(), it.crisisResources)
        }
        assertEquals("still here", chunks[4].content)
    }

    @Test
    fun `crisis_resources without international_url decodes to an empty link`() = runTest {
        val body = bodyOf(
            """data: {"type":"crisis_resources","resources":{"kind":"self_harm","emergency":{"number":"112"}}}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("", chunks[0].crisisResources!!.internationalUrl)
        assertEquals("112", chunks[0].crisisResources!!.emergency?.number)
    }

    // ── BITB-443: crisis_resources decodes per field ───────────────────────────

    private suspend fun crisisCard(resources: String): org.voxquieta.app.data.remote.models.CrisisResourcesDto {
        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        bodyOf("""data: {"type":"crisis_resources","resources":$resources}""" + "\n")
            .toChunkFlow()
            .collect { chunks.add(it) }
        return chunks.single().crisisResources!!
    }

    @Test
    fun `a bad line entry keeps the emergency number and the other lines`() = runTest {
        val card = crisisCard(
            """{"emergency":{"number":"112"},"lines":["oops",null,{"phone":"1"},{"name":5},""" +
                """{"name":"Good","phone":"116 123"}]}""",
        )

        assertEquals("112", card.emergency?.number)
        assertEquals(listOf("Good"), card.lines.map { it.name })
        assertEquals("116 123", card.lines.single().phone)
    }

    @Test
    fun `a bad emergency keeps the lines`() = runTest {
        listOf("\"112\"", "[]", "{}", """{"number":true}""", """{"number":{"x":1}}""").forEach { bad ->
            val card = crisisCard("""{"emergency":$bad,"lines":[{"name":"Good"}]}""")

            assertNull(bad, card.emergency)
            assertEquals(bad, listOf("Good"), card.lines.map { it.name })
        }
    }

    @Test
    fun `wrong-typed optional fields are dropped on their own`() = runTest {
        val card = crisisCard(
            """{"kind":{},"country":["IT"],"country_source":null,"international_url":7,""" +
                """"available_countries":["AT",{},null,"IT"],"emergency":{"number":"112"},""" +
                """"lines":[{"name":"Good","phone":"111","sms":{},"hours":[],"url":false,"verified":"true"}]}""",
        )

        assertEquals("self_harm", card.kind)
        assertNull(card.country)
        assertEquals("none", card.countrySource)
        assertEquals("", card.internationalUrl)
        assertEquals(listOf("AT", "IT"), card.availableCountries)
        assertEquals("112", card.emergency?.number)
        assertEquals(
            org.voxquieta.app.data.remote.models.CrisisLineDto(name = "Good", phone = "111"),
            card.lines.single(),
        )
    }

    @Test
    fun `unquoted digit dial values are still accepted`() = runTest {
        val card = crisisCard("""{"emergency":{"number":112},"lines":[{"name":"Good","phone":116123,"sms":741741}]}""")

        assertEquals("112", card.emergency?.number)
        assertEquals("116123", card.lines.single().phone)
        assertEquals("741741", card.lines.single().sms)
    }

    // ── BITB-320: error events are surfaced, not dropped ───────────────────────

    @Test
    fun `error event is surfaced as an error chunk with partial and message_id`() = runTest {
        val body = bodyOf(
            """data: {"content":"Partial answer","done":false}""" + "\n" +
                """data: {"type":"error","error":"An unexpected error occurred","partial":true,"message_id":"m-1"}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(2, chunks.size)
        assertEquals("Partial answer", chunks[0].content)
        assertEquals("error", chunks[1].type)
        assertEquals("An unexpected error occurred", chunks[1].errorMessage)
        assertTrue(chunks[1].partial)
        assertEquals("m-1", chunks[1].messageId)
    }

    @Test
    fun `error event without partial defaults to partial false and keeps error_code`() = runTest {
        val body = bodyOf(
            """data: {"type":"error","error":"busy","error_code":"upstream_unavailable","retry_after":5}""" + "\n",
        )

        val chunks = mutableListOf<org.voxquieta.app.data.remote.models.StreamChunkDto>()
        body.toChunkFlow().collect { chunks.add(it) }

        assertEquals(1, chunks.size)
        assertEquals("error", chunks[0].type)
        assertEquals("upstream_unavailable", chunks[0].errorCode)
        assertFalse(chunks[0].partial)
        assertEquals("", chunks[0].messageId)
    }
}
