package org.voxquieta.app.components

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * BITB-485: without `imageLoader`, MarkdownText falls back to a loader that fetches any image an
 * answer names. Reads the source, so that dropping the argument fails here.
 */
class AnswerImagesBlockedTest {

    @Test
    fun `every MarkdownText in an answer gets the refusing image loader`() {
        val path = "src/main/kotlin/org/voxquieta/app/presentation/components/ChatMessageItem.kt"
        val source = File(path).readText()

        val calls = Regex("""\bMarkdownText\(\n""").findAll(source).count()
        assertTrue("no MarkdownText call found in $path", calls > 0)
        assertEquals(calls, Regex("""\n\s+imageLoader = imageLoader,""").findAll(source).count())
        assertTrue(source.contains("val imageLoader = remember(context) { blockedImageLoader(context) }"))
    }
}
