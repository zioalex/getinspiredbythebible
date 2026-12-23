package org.voxquieta.app.data.remote.models

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import org.voxquieta.app.data.remote.api.ApiClient

/** BITB-398: the feedback body carries the trace metadata the API stores. */
class FeedbackRequestDtoTest {

    @Test
    fun `trace metadata is serialized under the snake_case API field names`() {
        val body = ApiClient.json.encodeToString(
            FeedbackRequestDto(
                messageId = "m1",
                rating = "negative",
                versesCited = listOf("John 3:16", "Psalm 23:1"),
                modelUsed = "claude-test",
                responseTimeMs = 1234,
                sessionId = "s1",
            ),
        )
        val obj = Json.parseToJsonElement(body).jsonObject
        assertEquals(
            listOf("John 3:16", "Psalm 23:1"),
            obj["verses_cited"]!!.jsonArray.map { it.jsonPrimitive.content },
        )
        assertEquals("claude-test", obj["model_used"]?.jsonPrimitive?.content)
        assertEquals("1234", obj["response_time_ms"]?.jsonPrimitive?.content)
        assertEquals("s1", obj["session_id"]?.jsonPrimitive?.content)
    }

    @Test
    fun `null trace metadata is omitted from the body`() {
        val body = ApiClient.json.encodeToString(FeedbackRequestDto(messageId = "m1", rating = "positive"))
        val obj = Json.parseToJsonElement(body).jsonObject
        assertFalse(obj.containsKey("verses_cited"))
        assertFalse(obj.containsKey("model_used"))
        assertFalse(obj.containsKey("response_time_ms"))
        assertFalse(obj.containsKey("session_id"))
        assertEquals("m1", obj["message_id"]?.jsonPrimitive?.content)
    }
}
