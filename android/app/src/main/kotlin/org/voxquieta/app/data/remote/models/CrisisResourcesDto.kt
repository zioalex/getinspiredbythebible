package org.voxquieta.app.data.remote.models

import kotlinx.serialization.EncodeDefault
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * Wire shape of the `crisis_resources` payload (BITB-255). Every field has a default so a
 * partially-populated payload still renders instead of being dropped. The same shape is
 * stored in Room (`MessageEntity.crisisJson`).
 *
 * Decoding is lossy per field (BITB-443, see [CrisisResourcesDtoSerializer]).
 */
@Serializable(with = CrisisResourcesDtoSerializer::class)
data class CrisisResourcesDto(
    val kind: String = "self_harm",
    val country: String? = null,
    val countrySource: String = "none",
    val emergency: CrisisEmergencyDto? = null,
    val lines: List<CrisisLineDto> = emptyList(),
    val internationalUrl: String = "",
    val availableCountries: List<String> = emptyList(),
)

/** Generated-serializer twin of [CrisisResourcesDto], used to encode it. */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
@SerialName("org.voxquieta.app.data.remote.models.CrisisResourcesDto")
private data class CrisisResourcesWire(
    @SerialName("kind") val kind: String = "self_harm",
    @SerialName("country") val country: String? = null,
    @SerialName("country_source") val countrySource: String = "none",
    @SerialName("emergency") val emergency: CrisisEmergencyDto? = null,
    @SerialName("lines") val lines: List<CrisisLineDto> = emptyList(),
    // BITB-433: the server supplies the real value; "" means "no link" (never a built-in
    // address). @EncodeDefault because the Room Json uses encodeDefaults=false, so the empty
    // value must still be written to the stored row.
    @EncodeDefault @SerialName("international_url") val internationalUrl: String = "",
    @SerialName("available_countries") val availableCountries: List<String> = emptyList(),
)

/**
 * BITB-443: reads the payload field by field, so one malformed line or wrong-typed field drops
 * only itself and never the valid emergency number (same as iOS and web). A payload that is not
 * a JSON object still throws [SerializationException]; the callers handle that.
 */
object CrisisResourcesDtoSerializer : KSerializer<CrisisResourcesDto> {
    override val descriptor: SerialDescriptor = CrisisResourcesWire.serializer().descriptor

    override fun serialize(encoder: Encoder, value: CrisisResourcesDto) {
        encoder.encodeSerializableValue(
            CrisisResourcesWire.serializer(),
            CrisisResourcesWire(
                kind = value.kind,
                country = value.country,
                countrySource = value.countrySource,
                emergency = value.emergency,
                lines = value.lines,
                internationalUrl = value.internationalUrl,
                availableCountries = value.availableCountries,
            ),
        )
    }

    override fun deserialize(decoder: Decoder): CrisisResourcesDto {
        val input = decoder as? JsonDecoder
            ?: throw SerializationException("crisis_resources can only be decoded from JSON")
        val obj = input.decodeJsonElement() as? JsonObject
            ?: throw SerializationException("crisis_resources is not a JSON object")
        return CrisisResourcesDto(
            kind = obj["kind"].string() ?: "self_harm",
            country = obj["country"].string(),
            countrySource = obj["country_source"].string() ?: "none",
            emergency = (obj["emergency"] as? JsonObject)
                ?.get("number").dialValue()
                ?.let { CrisisEmergencyDto(it) },
            lines = (obj["lines"] as? JsonArray)?.mapNotNull { line(it) }.orEmpty(),
            internationalUrl = obj["international_url"].string().orEmpty(),
            availableCountries = (obj["available_countries"] as? JsonArray)
                ?.mapNotNull { it.string() }
                .orEmpty(),
        )
    }

    /** A line needs an object with a string name; its other fields are dropped one by one. */
    private fun line(element: JsonElement): CrisisLineDto? {
        val obj = element as? JsonObject ?: return null
        val name = obj["name"].string() ?: return null
        return CrisisLineDto(
            name = name,
            phone = obj["phone"].dialValue(),
            sms = obj["sms"].dialValue(),
            hours = obj["hours"].string(),
            url = obj["url"].string(),
            verified = (obj["verified"] as? JsonPrimitive)
                ?.takeIf { !it.isString }
                ?.booleanOrNull ?: false,
        )
    }

    private fun JsonElement?.string(): String? = (this as? JsonPrimitive)?.takeIf { it.isString }?.content

    /** A phone number: a string, or an unquoted all-digit literal (the lenient Json took those). */
    private fun JsonElement?.dialValue(): String? = (this as? JsonPrimitive)
        ?.takeIf { p -> p.isString || (p.content.isNotEmpty() && p.content.all { it in '0'..'9' }) }
        ?.content
}

@Serializable
data class CrisisEmergencyDto(
    @SerialName("number") val number: String,
)

@Serializable
data class CrisisLineDto(
    @SerialName("name") val name: String,
    @SerialName("phone") val phone: String? = null,
    @SerialName("sms") val sms: String? = null,
    @SerialName("hours") val hours: String? = null,
    @SerialName("url") val url: String? = null,
    // Ops-only flag; ignored by the UI but tolerated on the wire.
    @SerialName("verified") val verified: Boolean = false,
)

/**
 * Request body for `POST api/v1/crisis-resources` (BITB-255). A body rather than query
 * parameters so the user's picked country is never part of the request URL.
 */
@Serializable
data class CrisisResourcesRequestDto(
    @SerialName("country") val country: String,
    @SerialName("language") val language: String? = null,
    @SerialName("kind") val kind: String,
)
