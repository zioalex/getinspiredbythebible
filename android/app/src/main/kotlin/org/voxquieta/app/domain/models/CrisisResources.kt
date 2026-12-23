package org.voxquieta.app.domain.models

import java.net.URI
import java.net.URISyntaxException

/**
 * One crisis line shown in the [CrisisResources] card (BITB-255). [name] and [hours] are
 * already localized by the server; [phone] / [sms] are display strings (dialable form is
 * derived at tap time).
 */
data class CrisisLine(
    val name: String,
    val phone: String? = null,
    val sms: String? = null,
    val hours: String? = null,
    val url: String? = null,
) {
    /** [url] when it can be opened as a web link (BITB-443); the raw value stays stored. */
    val usableUrl: String?
        get() = usableWebUrl(url)
}

/**
 * Emergency + crisis-line contacts the backend sends as the first event of a self-harm or
 * threat-to-others turn (BITB-255). Mirrors the web `CrisisResources` type.
 *
 * @param kind "self_harm" or "threat_to_others".
 * @param country ISO 3166-1 alpha-2 the contacts were picked for; null when international only.
 * @param countrySource "override" | "ip" | "locale" | "language_default" | "none".
 * @param emergencyNumber Local emergency number, null when unknown.
 * @param availableCountries Countries the "Not in X?" picker offers.
 */
data class CrisisResources(
    val kind: String,
    val country: String? = null,
    val countrySource: String = "none",
    val emergencyNumber: String? = null,
    val lines: List<CrisisLine> = emptyList(),
    val internationalUrl: String = "",
    val availableCountries: List<String> = emptyList(),
) {
    /**
     * [internationalUrl] when it is a well-formed http(s) URL with a host, else null (BITB-433).
     * The card hides the international link on null instead of falling back to a built-in address.
     */
    val usableInternationalUrl: String?
        get() = usableWebUrl(internationalUrl)
}

/** [raw] trimmed when it is a well-formed http(s) URL with a host, else null. */
internal fun usableWebUrl(raw: String?): String? {
    val candidate = raw?.trim().orEmpty()
    if (candidate.isEmpty()) return null
    val uri = try {
        URI(candidate)
    } catch (e: URISyntaxException) {
        return null
    }
    val scheme = uri.scheme?.lowercase()
    if (scheme != "http" && scheme != "https") return null
    return if (uri.host.isNullOrBlank()) null else candidate
}
