package org.voxquieta.app.data.streaming

import org.voxquieta.app.data.remote.models.CorrectionDto
import org.voxquieta.app.data.remote.models.CrisisResourcesDto
import org.voxquieta.app.data.remote.models.StreamChunkDto
import org.voxquieta.app.data.remote.models.VerseDto
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.ResponseBody
import timber.log.Timber

private val json = Json {
    ignoreUnknownKeys = true
    isLenient = true
}

/**
 * Parses a Server-Sent Events (SSE) [ResponseBody] into a [Flow] of [StreamChunkDto].
 *
 * The backend sends lines of the form:
 *   `data: {"content": "...", "done": false}`       — content chunk
 *   `data: {"type": "metadata", "message_id": "...", "model": "..."}` — metadata event
 * or the terminal sentinel:
 *   `data: [DONE]`
 *
 * Metadata events are emitted as a [StreamChunkDto] with `type="metadata"`, empty `content`,
 * and the `messageId`/`model` fields populated.  Content events (or legacy chunks with no
 * `type` field) are handled as before.
 *
 * The flow completes when either the `[DONE]` sentinel is received or the body is exhausted.
 */
fun ResponseBody.toChunkFlow(): Flow<StreamChunkDto> = flow {
    use { body ->
        val reader = body.charStream().buffered()
        var line: String?
        while (reader.readLine().also { line = it } != null) {
            val raw = line ?: continue
            if (!raw.startsWith("data:")) continue

            val data = raw.removePrefix("data:").trim()
            if (data == "[DONE]") break

            try {
                // Peek at the "type" field using JsonObject to branch the parser.
                val jsonObj = json.decodeFromString<JsonObject>(data)
                when (jsonObj["type"]?.jsonPrimitive?.contentOrNull) {
                    "metadata" -> {
                        // Extract metadata fields and emit a synthetic content-less chunk
                        // carrying messageId, model, detectedTranslation, and verses so the ViewModel can capture them.
                        val messageId = jsonObj["message_id"]?.jsonPrimitive?.contentOrNull ?: ""
                        val model = jsonObj["model"]?.jsonPrimitive?.contentOrNull ?: ""
                        val detectedTranslation = jsonObj["detected_translation"]?.jsonPrimitive?.contentOrNull ?: ""
                        val languageSuggestion = jsonObj["language_suggestion"]?.jsonPrimitive?.contentOrNull
                        // Extract verses from scripture_context.verses (the primary source for verse data).
                        val verses: List<VerseDto> = try {
                            val ctxEl = jsonObj["scripture_context"]
                            if (ctxEl != null && ctxEl !is JsonNull) {
                                val versesEl = (ctxEl as? JsonObject)?.get("verses")
                                if (versesEl != null) json.decodeFromJsonElement<List<VerseDto>>(versesEl)
                                else emptyList()
                            } else emptyList()
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse scripture_context.verses")
                            emptyList()
                        }
                        emit(
                            StreamChunkDto(
                                type = "metadata",
                                content = "",
                                done = false,
                                verses = verses,
                                messageId = messageId,
                                model = model,
                                detectedTranslation = detectedTranslation,
                                languageSuggestion = languageSuggestion,
                            ),
                        )
                    }
                    "completion" -> {
                        // Server-extracted verse citations (dual-source: LLM structured + regex).
                        val versesCited: List<String> = try {
                            val citedEl = jsonObj["verses_cited"]
                            if (citedEl != null) json.decodeFromJsonElement<List<String>>(citedEl)
                            else emptyList()
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse verses_cited")
                            emptyList()
                        }
                        // Backend-resolved cited verses (with text) so the panel can
                        // surface citations that fell outside the semantic pool.
                        val resolvedVerses: List<VerseDto> = try {
                            val versesEl = jsonObj["resolved_verses"]
                            if (versesEl != null) json.decodeFromJsonElement<List<VerseDto>>(versesEl)
                            else emptyList()
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse resolved_verses")
                            emptyList()
                        }
                        // Authoritative corrected body, present only when grounding
                        // rewrote a fabricated/mismatched verse quote.
                        val correctedMessage: String? =
                            jsonObj["corrected_message"]?.jsonPrimitive?.contentOrNull
                        val corrections: List<CorrectionDto> = try {
                            val correctionsEl = jsonObj["corrections"]
                            if (correctionsEl != null) {
                                json.decodeFromJsonElement<List<CorrectionDto>>(correctionsEl)
                            } else {
                                emptyList()
                            }
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse corrections")
                            emptyList()
                        }
                        // Suggested follow-up questions (BITB-149), absent/empty when suppressed.
                        val followUps: List<String> = try {
                            val followUpsEl = jsonObj["follow_ups"]
                            if (followUpsEl != null) json.decodeFromJsonElement<List<String>>(followUpsEl)
                            else emptyList()
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse follow_ups")
                            emptyList()
                        }
                        emit(
                            StreamChunkDto(
                                type = "completion",
                                versesCited = versesCited,
                                resolvedVerses = resolvedVerses,
                                correctedMessage = correctedMessage,
                                corrections = corrections,
                                followUps = followUps,
                            ),
                        )
                    }
                    "crisis_resources" -> {
                        // BITB-255: first event of a self-harm / threat turn. BITB-433: the
                        // server skips its markdown helpline text when the client supports the
                        // card, so a missing / null / undecodable payload must still produce a
                        // card (empty DTO -> heading + 112 hint), never silence. Failures are
                        // logged and never take the stream down. BITB-443: decoding is lossy per
                        // field, so only a payload that is not an object ends up empty here.
                        val resources: CrisisResourcesDto? = try {
                            jsonObj["resources"]?.takeIf { it !is JsonNull }
                                ?.let { json.decodeFromJsonElement<CrisisResourcesDto>(it) }
                        } catch (e: Exception) {
                            Timber.w(e, "SSE: failed to parse crisis_resources")
                            null
                        }
                        if (resources == null) {
                            Timber.w("SSE: crisis_resources without usable resources; emitting empty card")
                        }
                        emit(
                            StreamChunkDto(
                                type = "crisis_resources",
                                crisisResources = resources ?: CrisisResourcesDto(),
                            ),
                        )
                    }
                    "error" -> {
                        // BITB-320: surface the error event so the ViewModel can recover the
                        // reply (finalize) instead of silently saving a truncated answer.
                        emit(
                            StreamChunkDto(
                                type = "error",
                                errorMessage = jsonObj["error"]?.jsonPrimitive?.contentOrNull ?: "",
                                errorCode = jsonObj["error_code"]?.jsonPrimitive?.contentOrNull ?: "",
                                partial = jsonObj["partial"]?.jsonPrimitive?.contentOrNull == "true",
                                messageId = jsonObj["message_id"]?.jsonPrimitive?.contentOrNull ?: "",
                            ),
                        )
                    }
                    "content", null, "" -> {
                        // Standard content chunk or legacy plain chunk with no type field.
                        val chunk = json.decodeFromString<StreamChunkDto>(data)
                        emit(chunk)
                        if (chunk.done) break
                    }
                    else -> {
                        // Unknown type — log and skip to stay forward-compatible.
                        Timber.d("SSE: ignoring unknown chunk type: %s", jsonObj["type"]?.jsonPrimitive?.contentOrNull)
                    }
                }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                // Bug reports send this log: never the chunk, nor the exception text, which quotes it
                // (BITB-532).
                Timber.w("SSE: failed to parse chunk (%d chars): %s", data.length, e.javaClass.simpleName)
            }
        }
    }
}
