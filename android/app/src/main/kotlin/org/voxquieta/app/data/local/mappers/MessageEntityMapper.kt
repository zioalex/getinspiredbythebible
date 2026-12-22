package org.voxquieta.app.data.local.mappers

import org.voxquieta.app.data.local.MessageEntity
import org.voxquieta.app.data.remote.mappers.toDomain
import org.voxquieta.app.data.remote.mappers.toDto
import org.voxquieta.app.data.remote.models.CrisisResourcesDto
import org.voxquieta.app.domain.models.CrisisResources
import org.voxquieta.app.domain.models.Message
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.jsonObject
import timber.log.Timber

private val json = Json { ignoreUnknownKeys = true }

/** Rows written before BITB-433 omitted the default. */
private const val LEGACY_INTERNATIONAL_URL = "https://findahelpline.com"

/**
 * Maps a domain [Message] to a [MessageEntity] for Room storage.
 *
 * @param conversationId The owning conversation's ID.
 * @param createdAt Timestamp to attach; defaults to the current time.
 */
fun Message.toEntity(
    conversationId: String,
    createdAt: Long = System.currentTimeMillis(),
): MessageEntity = MessageEntity(
    id = id,
    conversationId = conversationId,
    role = role.name.lowercase(),
    content = content,
    versesJson = json.encodeToString(verses.map { it.toSerializable() }),
    createdAt = createdAt,
    crisisJson = crisisResources?.let { json.encodeToString(it.toDto()) },
    interrupted = isInterrupted,
)

/**
 * Maps a [MessageEntity] back to the domain [Message].
 *
 * [versesJson] may be empty or malformed if a message was persisted by an older
 * version of the app or if the DB row is somehow corrupted. Rather than crashing
 * with a [kotlinx.serialization.SerializationException], we log the problem and
 * fall back to an empty verse list so the rest of the conversation still loads.
 */
fun MessageEntity.toDomain(): Message = Message(
    id = id,
    role = if (role == "user") Message.Role.USER else Message.Role.ASSISTANT,
    content = content,
    verses = try {
        json.decodeFromString<List<SerializableVerse>>(versesJson).map { it.toDomain() }
    } catch (e: Exception) {
        Timber.w(e, "Failed to deserialize versesJson for message %s; defaulting to empty list", id)
        emptyList()
    },
    isStreaming = false,
    crisisResources = crisisJson?.let { decodeCrisisResources(id, it) },
    isInterrupted = interrupted,
)

/**
 * Decodes the persisted crisis card. A row that is not a JSON object degrades to "no card" (with
 * a warning) rather than failing the whole conversation load; a single bad field or line inside
 * it is dropped on its own (BITB-443).
 */
internal fun decodeCrisisResources(messageId: String, raw: String): CrisisResources? = try {
    val obj = json.parseToJsonElement(raw).jsonObject
    val withUrl = if ("international_url" in obj) {
        obj
    } else {
        // Rows written before BITB-433 omitted the default.
        JsonObject(obj + ("international_url" to JsonPrimitive(LEGACY_INTERNATIONAL_URL)))
    }
    json.decodeFromJsonElement<CrisisResourcesDto>(withUrl).toDomain()
} catch (e: Exception) {
    Timber.w(e, "Failed to deserialize crisisJson for message %s; dropping card", messageId)
    null
}
