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

    @Test
    fun `a link never crosses a line`() {
        for (text in listOf("## 로마서 5장\n\n3절:", "로마서 5장 3\n- 5절", "### 요한복음 3:16\n\n- 17절은")) {
            val result = injectVerseLinks(text, regex)
            val links = Regex("""\[[^\]]*]\(verse://[^)]*\)""").findAll(result).map { it.value }.toList()
            assertTrue("$text -> $result", links.none { it.contains('\n') || it.contains("/16-17") })
        }
    }

    @Test
    fun `spaced tilde is not a range and word endings are not books`() {
        assertTrue(injectVerseLinks("John 3:16 ~ 5 minutes", regex).contains("/3/16)"))
        for (text in listOf("의미가 5장 3절", "필요나 2장 3절", "나아가 5장 3절")) {
            assertEquals(text, injectVerseLinks(text, regex))
        }
    }
}
