package org.voxquieta.app.utils

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/**
 * Which church links may be opened (BITB-485). Mirrors `ChurchLinks.websiteURL` on iOS
 * (ios/App/VoxQuieta/Domain/ChurchFinder.swift).
 */
object ChurchLinks {

    /** The address to open, or null when [raw] is not an `http` or `https` web address. */
    fun websiteUrl(raw: String?): String? {
        val text = raw?.trim().orEmpty()
        if (text.isEmpty() || text.any { it.isWhitespace() }) return null

        val hasScheme = text.contains("://")
        // Without "://" a colon must start a port after a dotted host ("example.test:8080");
        // anything else such as "javascript:alert(1)" or "tel:123" is a scheme, not a website.
        val colon = text.indexOf(':')
        if (!hasScheme && colon >= 0) {
            val startsWithPort = text.getOrNull(colon + 1)?.isDigit() == true
            if (!startsWithPort || !text.substring(0, colon).contains('.')) return null
        }

        val candidate = if (hasScheme) text else "https://$text"
        // OkHttp skips extra slashes ("https:///x" would get host "x"), so check the host is there.
        val authority = candidate.substringAfter("://").takeWhile { it !in "/?#\\" }
        if (authority.isEmpty() || candidate.toHttpUrlOrNull() == null) return null

        // Android matches intent filters on the scheme case-sensitively.
        return candidate.substringBefore("://").lowercase() + "://" + candidate.substringAfter("://")
    }
}
