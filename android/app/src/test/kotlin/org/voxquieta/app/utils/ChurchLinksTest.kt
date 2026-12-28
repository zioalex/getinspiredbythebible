package org.voxquieta.app.utils

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** BITB-485: same cases as `testOnlyWebAddressesOpenFromAResult` on iOS, plus a few more. */
class ChurchLinksTest {

    private fun url(raw: String?) = ChurchLinks.websiteUrl(raw)

    @Test
    fun `web addresses open`() {
        assertEquals("https://example.test/a", url("https://example.test/a"))
        assertEquals("http://example.test", url("http://example.test"))
        assertEquals("https://example.test/church", url("example.test/church"))
        assertEquals("https://example.test:8080/x", url("example.test:8080/x"))
        assertEquals("https://example.test", url("  example.test  "))
        assertEquals("https://Example.test/A", url("HTTPS://Example.test/A"))
        assertEquals("https://kirche-münchen.test", url("kirche-münchen.test"))
    }

    @Test
    fun `everything else is refused`() {
        listOf(
            "javascript:alert(1)",
            "javascript://x",
            "tel://123",
            "tel:123",
            "intent://scan/#Intent;scheme=zxing;end",
            "file:///etc/hosts",
            "file://host/etc/hosts",
            "mailto:info@example.test",
            "https:///x",
            "https://",
            "two words",
            "  ",
            "",
            null,
        ).forEach { assertNull("expected $it to be refused", url(it)) }
    }
}
