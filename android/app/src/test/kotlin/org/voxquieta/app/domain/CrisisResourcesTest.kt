package org.voxquieta.app.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.voxquieta.app.domain.models.CrisisLine
import org.voxquieta.app.domain.models.CrisisResources

/** BITB-433: only a well-formed http(s) URL with a host is a usable international link. */
class CrisisResourcesTest {

    private fun usable(url: String) = CrisisResources(kind = "self_harm", internationalUrl = url).usableInternationalUrl

    @Test
    fun `https and http urls are usable, case-insensitive scheme, trimmed`() {
        assertEquals("https://example.org", usable("https://example.org"))
        assertEquals("http://example.org/x", usable("http://example.org/x"))
        assertEquals("HTTPS://example.org", usable("HTTPS://example.org"))
        assertEquals("https://example.org", usable("  https://example.org  "))
    }

    @Test
    fun `unusable urls give null`() {
        listOf("", "   ", "example.org", "javascript:alert(1)", "tel:112", "https://", "ht tp://x", "ftp://example.org")
            .forEach { assertNull("'$it'", usable(it)) }
    }

    @Test
    fun `a line url is usable only as an http(s) url with a host`() {
        fun line(url: String?) = CrisisLine(name = "Line", url = url)

        assertEquals("https://example.org", line(" https://example.org ").usableUrl)
        listOf(null, "", "javascript:alert(1)", "example.org", "https://", "ftp://example.org")
            .forEach { assertNull("'$it'", line(it).usableUrl) }
        // The raw value is kept for storage.
        assertEquals("example.org", line("example.org").url)
    }

    @Test
    fun `default card has no international url`() {
        assertEquals("", CrisisResources(kind = "self_harm").internationalUrl)
        assertNull(CrisisResources(kind = "self_harm").usableInternationalUrl)
    }
}
