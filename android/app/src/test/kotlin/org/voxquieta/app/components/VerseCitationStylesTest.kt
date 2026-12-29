package org.voxquieta.app.components

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.voxquieta.app.presentation.components.buildVerseRefRegex
import org.voxquieta.app.presentation.components.cjkBookNamesFrom
import org.voxquieta.app.presentation.components.injectVerseLinks
import org.voxquieta.app.utils.LOCALIZED_BOOK_TO_ENGLISH

/**
 * BITB-509: `5장 3절` / `5章3节`. Recognition parity with the backend and web is covered by
 * tests/fixtures/verse_reference_corpus.json (VerseCorpusParityTest); this covers the link text
 * and the negatives.
 */
class VerseCitationStylesTest {

    private val regex = buildVerseRefRegex(
        LOCALIZED_BOOK_TO_ENGLISH.keys.filter { it.contains(' ') && !it.first().isDigit() },
        cjkBookNamesFrom(LOCALIZED_BOOK_TO_ENGLISH),
    )

    @Test
    fun `link text is the citation as written`() {
        for (text in listOf("로마서 5장 3절", "로마서 5장 3-5절", "로마서 8:28절", "罗马书 5章3节")) {
            val result = injectVerseLinks(text, regex)
            assertTrue("$text -> $result", result.startsWith("**[$text](verse://"))
            assertTrue("$text -> $result", result.endsWith(")**"))
        }
    }

    @Test
    fun `link target carries chapter and verse`() {
        assertEquals(
            "**[罗马书 5章3节](verse://romans/5/3?localizedBook=%E7%BD%97%E9%A9%AC%E4%B9%A6)**",
            injectVerseLinks("罗马书 5章3节", regex, localizedToEnglish = mapOf("罗马书" to "romans")),
        )
    }

    @Test
    fun `chapter marker without a verse marker does not link a verse`() {
        for (text in listOf("로마서 5장 3가지 이유", "로마서 5장 3 절대", "罗马书 5章3个要点")) {
            val result = injectVerseLinks(text, regex)
            assertTrue("$text -> $result", !result.contains("/5/3"))
        }
    }
}
