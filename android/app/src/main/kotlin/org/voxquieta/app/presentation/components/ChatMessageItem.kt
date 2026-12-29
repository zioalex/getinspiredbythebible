package org.voxquieta.app.presentation.components

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Typeface
import android.text.Spannable
import android.text.style.BackgroundColorSpan
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.widget.Toast
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.LocalTextSelectionColors
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.text.selection.TextSelectionColors
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.core.app.ShareCompat
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import org.voxquieta.app.R
import org.voxquieta.app.domain.models.Message
import org.voxquieta.app.domain.models.Verse
import org.voxquieta.app.utils.VerseGrammar
import org.voxquieta.app.utils.knownBooks
import org.voxquieta.app.utils.normalizeBookName
import org.voxquieta.app.utils.normalizeRangeSeparators
import org.voxquieta.app.utils.normalizeTraditionalToSimplified
import org.voxquieta.app.utils.normalizeVerseDigits
import org.voxquieta.app.presentation.viewmodels.ChapterSheetState
import dev.jeziellago.compose.markdowntext.MarkdownText
import java.net.URLDecoder
import java.net.URLEncoder

/**
 * Minimal data class representing a verse reference parsed from a tapped markdown link.
 * We only have book/chapter/verseNumber from the URL; text will be shown once the chapter loads.
 */
internal data class PendingVerseLink(
    val book: String,
    val chapter: Int,
    val verseNumber: Int,
    val translation: String?,
    val localizedBook: String? = null,
)

/**
 * Regex matching standalone Bible verse references in message text.
 * Captures: group 1 = book name, group 2 = chapter number, group 3 = verse (may include range).
 *
 * `(?U)` enables Unicode mode so \p{L} matches any Unicode letter, supporting
 * non-English book names in addition to English.
 *
 * Examples matched:
 *   - English:       "John 3:16", "1 Corinthians 13:4", "Song of Solomon 2:1"
 *   - German:        "Johannes 3:16", "Römer 8:28", "1. Mose 1:1", "2. Könige 5:14"
 *   - Italian:       "Giovanni 3:16", "Salmi 23:1", "Romani 8:28"
 *   - Spanish:       "Juan 3:16", "Génesis 1:1", "Romanos 8:28", "Apocalipsis 21:4"
 *   - French:        "Jean 3:16", "Genèse 1:1", "Romains 8:28", "Psaumes 23:1"
 *   - Portuguese:     "João 3:16", "Gênesis 1:1", "Salmos 23:1", "Apocalipse 21:4"
 *   - Russian:       "Иоанн 3:16", "Псалтирь 23:1", "Плач Иеремии 3:3",
 *                   "1 Коринфянам 13:4", "Откровение 21:4"
 *   - Chinese:        "约翰福音 3:16", "诗篇 23:1", "创世记 1:1", "耶利米哀歌 3:3"
 *   - Korean:         "요한복음 3:16", "시편 23:1", "창세기 1:1", "예레미야 애가 3:3"
 *
 * We exclude references already inside a markdown link by checking the character before the
 * match in the replace lambda (if preceded by '[', the ref is already a link display text).
 */
// Grammar fragments composed from VerseGrammar (BITB-113) — tests/fixtures/verse_grammar.json
// is the single source of truth for the connector words, the CV/range separators, the
// non-ASCII digit ranges, and the CJK/Korean bracket pairs; VerseGrammar.kt (generated by
// scripts/generate_localized_book_map.py) exports the raw pieces, and this file does its own
// escaping/composition into regex source fragments — never a compiled Regex is exported from
// the generated object.
private val CONNECTOR_ALTERNATION = VerseGrammar.CONNECTOR_WORDS.joinToString("|")
private val CV_SEPARATOR_CLASS =
    VerseGrammar.CHAPTER_VERSE_SEPARATORS.joinToString("") { it.toString() }
private val RANGE_SEPARATOR_CLASS =
    VerseGrammar.RANGE_SEPARATORS.joinToString("") { it.toString() }
private val NON_ASCII_DIGIT_CLASS =
    VerseGrammar.NON_ASCII_DIGIT_RANGES.joinToString("") { "${it.start}-${it.end}" }

// BITB-509: `5장 3절` / `5章3节`. A chapter marker separates only when a verse marker follows
// the verse number or range, so `5장 3가지` is not a citation.
private val CHAPTER_MARKER_CLASS = VerseGrammar.CHAPTER_MARKERS.joinToString("")
private val VERSE_MARKER_CLASS = VerseGrammar.VERSE_MARKERS.joinToString("")

// Only the closing brackets are needed here — unlike versePatterns.ts, ChatMessageItem's
// patterns never gate a match on an opening bracket before the book name.
private val CLOSE_BRACKETS = VerseGrammar.CJK_BRACKET_PAIRS.joinToString("") { it.close.toString() }

// Book-name sub-pattern (multi-word, with connector words like "of", "de", "van", …).
// First character is any Unicode letter \p{L} (upper OR lower case) so that lowercase-emitted
// references ("as john 3:16 says") are detected too — the previous \p{Lu}\p{Lo} (uppercase /
// caseless only) silently dropped them. False positives are no longer prevented by casing but
// by the isKnownBook() allowlist gate + rewind loop in injectVerseLinks (mirrors the web).
// Continuation chars include \p{M} (combining marks) for Hindi/Arabic diacritics.
// Connector words (CONNECTOR_ALTERNATION, from VerseGrammar.kt) include Western
// (of, de, des, …), Hindi (के), and Arabic article (ال).
// The connector-repeat group is bounded to {0,VerseGrammar.CONNECTOR_REPEAT_MAX} (BITB-114,
// currently {0,3}): unbounded `*` here let adversarial input (long chains of connector words)
// drive superlinear-time regex backtracking. VerseGrammar.CONNECTOR_REPEAT_MAX (BITB-113) is
// the shared UPPER bound with versePatterns.ts's connector-repeat group — that file's header
// explains why the *lower* bound (0 here vs. 1 there) legitimately differs by platform: this
// BOOK_NAME pattern is one alternation shared by single- and multi-word books (so it must
// allow zero connector repeats), while versePatterns.ts uses a dedicated "word CONNECTOR
// word" fallback branch requiring at least one. No real supported book name needs more than
// one connector (e.g. "Song of Solomon", "Cantico dei Cantici" — see
// LocalizedBookToEnglish.kt); {0,3} keeps 3x headroom while eliminating the unbounded blowup.
private val BOOK_NAME =
    "[\\p{L}][\\p{L}\\p{M}\\d]*" +
        "(?:\\s+(?:$CONNECTOR_ALTERNATION)" +
        "\\s+[\\p{L}][\\p{L}\\p{M}\\d]*){0,${VerseGrammar.CONNECTOR_REPEAT_MAX}}"

// Two alternatives joined by '|' so that numbered-prefix books require chapter:verse
// while un-numbered books also support chapter-only references (e.g. "Psalm 23").
// We do NOT use (?U) — \p{Lu}/\p{Lo}/\p{L} stay Unicode, but \w/\b stay ASCII.
// We use (?!\d) instead of \b to terminate digit sequences for CJK compatibility:
// \b requires a \w↔\W transition, but in Java without (?U) the behaviour at CJK
// boundaries is unreliable across JVM versions. (?!\d) is simpler and always works.

// Conditional whitespace sub-pattern: after a CJK (Han) or Hangul (Korean) character,
// or a closing bracket (CLOSE_BRACKETS, from VerseGrammar.kt: 》」』), the space between
// book name and chapter number is optional (\s*); otherwise at least one space is required
// (\s+). This enables matching "约翰福音10:28", "요한복음3:16", "《约翰福音》3:16",
// "「요한복음」3:16" while still requiring "John 3:16".
// Not `const val` (unlike before BITB-113): it must be composed at runtime from
// VerseGrammar.kt's CLOSE_BRACKETS, which Kotlin's `const` compile-time-constant rule
// does not allow referencing.
private val COND_WS = "(?:(?<=[\\p{IsHan}\\p{IsHangul}$CLOSE_BRACKETS])\\s*|\\s+)"

// Chapter/verse digit class: plain \d only matches ASCII 0-9 in Java regex (no
// UNICODE_CHARACTER_CLASS flag is set), so the non-ASCII ranges (NON_ASCII_DIGIT_CLASS,
// from VerseGrammar.kt: Devanagari ०-९ U+0966-U+096F, Eastern Arabic ٠-٩ U+0660-U+0669)
// must be listed explicitly — mirrors the frontend's versePatterns.ts, which sources the
// same ranges from the same generated fragment (tests/fixtures/verse_grammar.json,
// BITB-113) for the same reason. Not `const val` for the same reason as COND_WS above.
private val CV_DIGIT = "[0-9$NON_ASCII_DIGIT_CLASS]"

// A range may be spaced ("3 - 5절") only when a verse marker closes it.
private val SPACED_END = "(?=$CV_DIGIT+[$VERSE_MARKER_CLASS])"
private val RANGE_SEP =
    "(?:[$RANGE_SEPARATOR_CLASS]" +
        "|\\h+[$RANGE_SEPARATOR_CLASS]\\h*$SPACED_END" +
        "|[$RANGE_SEPARATOR_CLASS]\\h+$SPACED_END)"

// Refuses a book name glued to a Hangul word it merely ends (아가 in 나아가).
private val WORD_START_ONLY =
    "(?!(?<=\\p{IsHangul})(?:${VerseGrammar.HANGUL_WORD_START_ONLY_BOOKS.joinToString("|")}))"

private val CV_SEP =
    // \h, not \s: a citation never crosses a line.
    "(?:[$CV_SEPARATOR_CLASS]|\\h*[$CHAPTER_MARKER_CLASS]" +
        "(?=\\h*$CV_DIGIT+(?:\\h*[$RANGE_SEPARATOR_CLASS]\\h*$CV_DIGIT+)?[$VERSE_MARKER_CLASS])\\h*)"
private val VERSE_MARKER_OPT = "[$VERSE_MARKER_CLASS]?"

/** Fallback regex used before book-name data loads from the API. */
internal val DEFAULT_VERSE_REF_REGEX = Regex(
    // Alt 1 — numbered prefix ("1 ", "2 ", "3 ", "1. ", "2. ", "3. "), colon REQUIRED.
    // Also handles Russian Synodal dash style ("1-я ", "1-е ", "2-я ") where a 1–2 letter
    // ordinal suffix follows the dash (lowercase Cyrillic, so \p{L}\p{M} not \p{Lu}\p{Lo}).
    // Allows multiple trailing words (e.g. Arabic "1 أخبار الأيام" = 1 Chronicles = 3 words).
    // The Alt-1 trailing-word group below (after $BOOK_NAME) is bounded to {0,3} (BITB-117,
    // closing the residual gap BITB-114 flagged): it was an unbounded `*`, which left this
    // numbered-prefix branch open to the same superlinear-backtracking ReDoS shape BITB-114
    // closed for the connector-repeat group above. Checked against every numbered-prefix entry
    // in LocalizedBookToEnglish.kt across all locales: the real max is exactly 1 trailing word
    // (e.g. Arabic "1 أخبار الأيام" = "1 Chronicles" — "أخبار" is matched by $BOOK_NAME,
    // "الأيام" is the one trailing word). {0,3} keeps 3x headroom, matching BITB-114's own bound.
    // See docs/DONE/BITB-117-android-verse-parser-alt1-redos-residual.md.
    "([1-5](?:[\\s.][\\s]?|-[\\p{L}\\p{M}]{1,2}\\s+)$BOOK_NAME(?:\\s+[\\p{L}][\\p{L}\\p{M}\\d]+){0,3})\\s+($CV_DIGIT+)$CV_SEP($CV_DIGIT+(?:$RANGE_SEP$CV_DIGIT+)?)(?!$CV_DIGIT)$VERSE_MARKER_OPT" +
        "|" +
        // Alt 2 — no prefix. Colon branch or chapter-only branch (with guard).
        // Chapter-only uses (?!\s+[\p{Lu}\p{Lo}]) so that "See 1 Corinthians..." does NOT
        // match "See" as book + "1" as chapter; the digit must not be followed by a word
        // that looks like a book name (preventing false numbered-book splits).
        // NOTE: this guard intentionally stays UPPERCASE (\p{Lu}\p{Lo}), unlike the book-name
        // pattern which was relaxed to any letter. It disambiguates a numbered book (next word
        // is a capitalized "Corinthians") from ordinary prose after a chapter-only reference
        // ("Psalm 23 is comforting"); relaxing it to \p{L} would break chapter-only refs
        // followed by a lowercase word.
        // Uses COND_WS so CJK/Hangul book names can abut the chapter number without a space.
        // [$CLOSE_BRACKETS] (from VerseGrammar.kt) optionally consumes a closing bracket
        // after the book name (e.g. 《约翰福音》3:16 or 「요한복음」3:16) so it does not
        // block the match.
        "$WORD_START_ONLY($BOOK_NAME)[$CLOSE_BRACKETS]?$COND_WS($CV_DIGIT+)(?:$CV_SEP($CV_DIGIT+(?:$RANGE_SEP$CV_DIGIT+)?)(?!$CV_DIGIT)$VERSE_MARKER_OPT|(?!$CV_DIGIT)(?!\\s+[\\p{Lu}\\p{Lo}]))"
)

/**
 * Builds a [Regex] for matching verse references that includes explicit alternations for
 * [multiWordNames] (server-provided multi-word book names, sorted longest-first) and
 * [cjkBookNames] (CJK book names that may appear without a space before the chapter number).
 *
 * Each name is regex-escaped and spaces are replaced with `\s+` for flexible whitespace
 * matching.  The multi-word names are embedded into the book-name sub-pattern so that the
 * overall capture group structure remains identical to [DEFAULT_VERSE_REF_REGEX]:
 *   - Groups 1–3: numbered-prefix match
 *   - Groups 4–6: un-prefixed match (with or without verse number)
 *
 * When [cjkBookNames] are provided, the generic [BOOK_NAME] pattern is modified to exclude
 * Han characters as a first character (`(?!\p{IsHan})`) so that only the explicit CJK
 * alternation matches Chinese book names — preventing greedy over-matching in embedded text.
 *
 * Falls back to [DEFAULT_VERSE_REF_REGEX] when both lists are empty.
 */
internal fun buildVerseRefRegex(
    multiWordNames: List<String>,
    cjkBookNames: List<String> = emptyList(),
): Regex {
    if (multiWordNames.isEmpty() && cjkBookNames.isEmpty()) return DEFAULT_VERSE_REF_REGEX

    // Escape regex special chars in each name, then replace spaces with \s+ for flexible
    // whitespace matching. We cannot use Regex.escape() here because it wraps the whole
    // string in \Q...\E, which prevents per-character manipulation. Instead we escape
    // only the characters that are special in Java regex and replace spaces with \s+.
    val regexSpecialChars = Regex("""[.+*?^${'$'}{}()\[\]|\\]""")
    val escapedMultiWord = if (multiWordNames.isNotEmpty()) {
        multiWordNames.joinToString("|") { name ->
            regexSpecialChars.replace(name) { "\\${it.value}" }
                .replace(" ", "\\s+")
        }
    } else null

    // CJK book names: sorted longest-first, escaped, joined as alternation.
    val escapedCjk = if (cjkBookNames.isNotEmpty()) {
        cjkBookNames.sortedByDescending { it.length }.joinToString("|") { name ->
            regexSpecialChars.replace(name) { "\\${it.value}" }
        }
    } else null

    // When CJK alternation is present, prevent the generic BOOK_NAME from matching Han
    // characters as a first character — only the explicit CJK alternation handles those.
    // When CJK/Hangul alternation is present, prevent the generic BOOK_NAME from matching
    // Han or Hangul characters as a first character — only the explicit alternation handles those.
    val genericBookName = if (escapedCjk != null) {
        "(?!\\p{IsHan}|\\p{IsHangul})$BOOK_NAME"
    } else BOOK_NAME

    // Build a dynamic book-name pattern that first tries server names (longest-first),
    // then CJK names, then falls back to the generic Unicode pattern.
    val dynamicBookName = buildString {
        append("(?:")
        var needsPipe = false
        if (escapedMultiWord != null) { append(escapedMultiWord); needsPipe = true }
        if (escapedCjk != null) { if (needsPipe) append("|"); append(escapedCjk); needsPipe = true }
        if (needsPipe) append("|")
        append(genericBookName)
        append(")")
    }

    return Regex(
        // Alt 1 — numbered prefix, colon REQUIRED (see DEFAULT_VERSE_REF_REGEX comments)
        // The trailing-word group below is bounded to {0,3} (BITB-117, closing the residual
        // gap BITB-114 flagged): it was an unbounded `*`. Real max trailing-word count found
        // across LocalizedBookToEnglish.kt is 1 (e.g. Arabic "1 أخبار الأيام" = "1 Chronicles").
        // {0,3} keeps 3x headroom, matching BITB-114's bound. See
        // docs/DONE/BITB-117-android-verse-parser-alt1-redos-residual.md.
        "([1-5](?:[\\s.][\\s]?|-[\\p{L}\\p{M}]{1,2}\\s+)$dynamicBookName(?:\\s+[\\p{L}][\\p{L}\\p{M}\\d]+){0,3})\\s+($CV_DIGIT+)$CV_SEP($CV_DIGIT+(?:$RANGE_SEP$CV_DIGIT+)?)(?!$CV_DIGIT)$VERSE_MARKER_OPT" +
            "|" +
            // Alt 2 — no prefix. Uses COND_WS for CJK/Hangul no-space support.
            // [$CLOSE_BRACKETS] (from VerseGrammar.kt) optionally consumes closing bracket after book name.
            "$WORD_START_ONLY($dynamicBookName)[$CLOSE_BRACKETS]?$COND_WS($CV_DIGIT+)(?:$CV_SEP($CV_DIGIT+(?:$RANGE_SEP$CV_DIGIT+)?)(?!$CV_DIGIT)$VERSE_MARKER_OPT|(?!$CV_DIGIT)(?!\\s+[\\p{Lu}\\p{Lo}]))"
    )
}

/**
 * Han (Chinese) and Hangul (Korean) book names of length >= 2 from [localizedToEnglish],
 * longest first, for [buildVerseRefRegex]'s no-space alternation.
 *
 * BOTH scripts must be included: as soon as the list is non-empty, [buildVerseRefRegex]
 * excludes Han AND Hangul from its generic book-name pattern, so a Han-only list silently
 * stops matching Korean references ("요한복음 3:16") the moment the server's book-name map
 * loads.
 */
internal fun cjkBookNamesFrom(localizedToEnglish: Map<String, String>): List<String> =
    localizedToEnglish.keys
        .filter { key ->
            // A glued book number is allowed (1코린토서, BITB-509).
            val name = if (key.isNotEmpty() && key[0] in '1'..'3') key.drop(1) else key
            name.length >= 2 && name.all { ch ->
                val script = Character.UnicodeScript.of(ch.code)
                script == Character.UnicodeScript.HAN || script == Character.UnicodeScript.HANGUL
            }
        }
        .sortedByDescending { it.length }

private const val VERSE_SCHEME = "verse://"

/**
 * Resolves the book name to use as the `verse://` link **target** so the chapter lookup
 * succeeds even when the LLM labelled the reference in the wrong language.
 *
 * Priority:
 *  1. [normalizeBookName] against the backend `localized_to_english` map — resolves
 *     localized names (e.g. German "Matthäus" → "Matthew", "2 Korinther" → "2 Corinthians").
 *  2. If the map misses (e.g. the Latin/Vulgate "Proverbia", which is in no map) fall back
 *     to the authoritative per-message [verses] list: if exactly one cited verse has this
 *     [chapter]:[verse], use its canonical [Verse.book]. This bypasses the wrong label.
 *  3. Otherwise leave the raw name unchanged (already-English, or genuinely unknown) — the
 *     existing behaviour, so there is no regression.
 *
 * The displayed link text is unaffected; only the link target book is resolved here.
 */
private fun resolveLinkBook(
    rawBook: String,
    chapter: String,
    verse: String,
    verses: List<Verse>,
    localizedToEnglish: Map<String, String>,
): String {
    val normalized = normalizeBookName(rawBook, localizedToEnglish)
    if (normalized != rawBook) return normalized

    val chapterNum = normalizeVerseDigits(chapter).toIntOrNull()
    val verseNum = normalizeVerseDigits(verse).toIntOrNull()
    if (chapterNum != null && verseNum != null) {
        val candidates = verses
            .filter { it.chapter == chapterNum && it.verse == verseNum }
            .map { it.book }
            .distinct()
        if (candidates.size == 1) return candidates.first()
    }
    return rawBook
}

/**
 * Rewrites verse references in [markdown] as markdown links using the `verse://` scheme.
 *
 * E.g. "John 3:16" → "[John 3:16](verse://John/3/16)"
 * E.g. "Psalm 23"  → "[Psalm 23](verse://Psalm/23)"   (chapter-only, no verse number)
 *
 * The book name is URL-encoded so that spaces survive the round-trip through the Markwon
 * link renderer.  References already inside a markdown link (e.g. `[John 3:16](verse://…)`)
 * are left unchanged by checking that the character before the match is not `[`.
 *
 * The **displayed** text keeps the book name as the LLM wrote it (e.g. German "Proverbia
 * 17:17"), but the link **target** is resolved via [resolveLinkBook] so the chapter lookup
 * works even when the label is wrong-language.
 *
 * @param verseRefRegex The regex to use for matching verse references. Defaults to
 *   [DEFAULT_VERSE_REF_REGEX]; pass a dynamically built regex from [buildVerseRefRegex]
 *   once API book-name data has loaded.
 * @param verses The verses the backend cited for this message; used to resolve the link
 *   target book by chapter:verse when the written name isn't in the book-name map.
 * @param localizedToEnglish The backend `localized_to_english` book-name map.
 */
internal fun injectVerseLinks(
    markdown: String,
    verseRefRegex: Regex = DEFAULT_VERSE_REF_REGEX,
    verses: List<Verse> = emptyList(),
    localizedToEnglish: Map<String, String> = emptyMap(),
): String {
    // Allowlist computed once and reused for every candidate (see knownBooks docs).
    val known = knownBooks(localizedToEnglish)

    // Match against a Simplified-Chinese shadow copy (BITB-110, mirroring the web's
    // linkifyVerses.ts) so a Traditional book name (e.g. "約翰福音") is recognised: the
    // book-name alternation `buildVerseRefRegex` builds from server/bundled names, and the
    // `known` allowlist above, are both Simplified-only. normalizeTraditionalToSimplified is
    // length-preserving, so every match/group range found below stays a valid offset into the
    // ORIGINAL `markdown` too -- which is what every display-facing slice below reads from,
    // keeping a Traditional-script user's own words on screen instead of silently rewriting them.
    val search = normalizeTraditionalToSimplified(markdown)

    // Manual scan (instead of Regex.replace) so we can rewind on a rejected match. The verse
    // regex deliberately accepts any "Word digit:digit" shape and is case-agnostic at the book
    // position, so a greedy alternative can swallow the words *before* a real reference
    // ("you of Psalm 56:9" -> book "you of Psalm"). Such a match fails the isKnownBook gate; we
    // then rewind one character past its start so the embedded reference ("Psalm 56:9") still
    // gets linked. This mirrors the web highlightText()/extractVerseReferences() rewind.
    val out = StringBuilder(markdown.length)
    var appendedUpTo = 0 // markdown copied into `out` up to here (exclusive)
    var searchStart = 0
    while (true) {
        val result = verseRefRegex.find(search, searchStart) ?: break
        val g = result.groupValues

        // Alt 1 (numbered prefix) populates groups 1-3; Alt 2 populates groups 4-6. `shadowBook`
        // comes from the Simplified `search` copy (used for lookups below); `bookRange` is that
        // same capture group's offsets, valid into `markdown` too (length-preserving), used to
        // recover the ORIGINAL (possibly Traditional) display text for the book.
        val shadowBook: String
        val bookRange: IntRange
        val chapter: String
        val verse: String
        if (g[1].isNotEmpty()) {
            shadowBook = g[1]; bookRange = result.groups[1]!!.range
            chapter = g[2]; verse = g[3]
        } else {
            shadowBook = g[4]; bookRange = result.groups[4]!!.range
            chapter = g[5]; verse = g[6]
        }

        // Reject anything that is not a real Bible book, then rewind so a valid reference
        // hidden inside a greedy over-match is still recovered. `searchStart` strictly
        // increases, so this cannot loop forever.
        if (shadowBook.trim().lowercase() !in known) {
            searchStart = result.range.first + 1
            continue
        }

        // Copy the untouched text between the previous output point and this match.
        out.append(markdown, appendedUpTo, result.range.first)

        // If the match is immediately preceded by '[', it is already the display text of a
        // markdown link -- leave it unchanged to avoid double-wrapping. Sliced from the
        // ORIGINAL markdown (not `result.value`, which is a substring of the Simplified `search`
        // copy) so a Traditional-script reference already inside a link is not silently rewritten.
        val before = if (result.range.first > 0) markdown[result.range.first - 1] else ' '
        if (before == '[') {
            out.append(markdown, result.range.first, result.range.last + 1)
        } else {
            // Display-facing book text: sliced from the ORIGINAL markdown at the shadow match's
            // own offsets, so it shows exactly what the LLM/user wrote (Traditional or
            // Simplified) even though `shadowBook` (always Simplified) is what drove the
            // isKnownBook/resolveLinkBook lookups.
            val book = markdown.substring(bookRange.first, bookRange.last + 1)
            val linkBook = resolveLinkBook(shadowBook, chapter, verse, verses, localizedToEnglish)
            val encodedBook = URLEncoder.encode(linkBook, "UTF-8")
            // Preserve the chapter/verse separator the source used (":", "," or the fullwidth
            // "：") so a German / French / Italian citation like "Römer 13,1" is not rewritten
            // to "13:1". The separator is the character right after the chapter digits (the
            // regex allows nothing in between); chapter-only matches have none, and the verse
            // is empty then. The display text keeps the digits and range separator as written.
            val chapterGroup = result.groups[if (g[1].isNotEmpty()) 2 else 5]!!.range
            val sep = if (verse.isNotEmpty()) search[chapterGroup.last + 1] else ':'
            // "5장 3절" / "3:16절" (BITB-509) cannot be rebuilt from its parts: show it as written.
            val asWritten = verse.isNotEmpty() &&
                (sep !in VerseGrammar.CHAPTER_VERSE_SEPARATORS ||
                    search[result.range.last] in VerseGrammar.VERSE_MARKERS)
            val display = when {
                asWritten -> markdown.substring(result.range.first, result.range.last + 1)
                verse.isNotEmpty() -> "$book $chapter$sep$verse"
                else -> "$book $chapter"
            }
            // The verse:// target carries ASCII digits and "-" only (BITB-179), whatever the
            // source used (Devanagari / fullwidth digits, "～" / "〜" ranges).
            val urlChapter = normalizeVerseDigits(chapter)
            val urlVerse = if (verse.isNotEmpty()) {
                "/" + normalizeRangeSeparators(normalizeVerseDigits(verse)).filterNot { it.isWhitespace() }
            } else {
                ""
            }
            // Carry the localized book token in the URL so parseVerseLink can set it on
            // PendingVerseLink without discarding the name the LLM used -- in its original script.
            val localizedParam = if (shadowBook != linkBook) {
                "?localizedBook=${URLEncoder.encode(book, "UTF-8")}"
            } else {
                ""
            }
            val link = "[$display]($VERSE_SCHEME$encodedBook/$urlChapter$urlVerse$localizedParam)"
            // Wrap in bold so verse references are visually prominent (matching the web's
            // font-semibold styling) regardless of whether the LLM already used bold markdown.
            // If the LLM already wrapped the ref in ** (before == '*'), the surrounding **
            // in the original text stays in place and provides the bold -- just linkify.
            out.append(if (before == '*') link else "**$link**")
        }

        appendedUpTo = result.range.last + 1
        searchStart = result.range.last + 1
    }
    out.append(markdown, appendedUpTo, markdown.length)
    return out.toString()
}

// Matches any quoted text with supported quote-mark pairs, minimum 3 content chars.
// Mirrors the web's highlightQuotes() which matches all double-quoted text, extended with
// language-specific quote pairs for curly, guillemet, German, and CJK styles.
// Opening: " straight (U+0022), \u201C left curly, \u201D right curly (German open),
//          \u00AB guillemet, \u201E German low-9, \u300C CJK corner, \u300A double CJK.
// Closing: " straight (U+0022), \u201D right curly, \u201C left curly (German close),
//          \u00BB guillemet, \u300D CJK corner, \u300B double CJK.
internal val QUOTE_HIGHLIGHT_REGEX = Regex(
    "([\u0022\u201C\u201D\u00AB\u201E\u300C\u300A]" +
        "(?:[^\u0022\u201C\u201D\u00BB\u300D\u300B\n]{3,})" +
        "[\u0022\u201D\u201C\u00BB\u300D\u300B])"
)

internal fun injectVerseQuoteHighlights(markdown: String): String = markdown

/** A parsed server citation, e.g. "John 3:16-17" -> (John, 3, 16, 17). */
internal data class CitedRef(
    val book: String,
    val chapter: Int,
    val verseStart: Int,
    val verseEnd: Int,
)

// Server citation grammar: "<book> <chapter><sep><verse>[<range-sep><verse>]". The book is lazy so
// a numbered book ("1 John") keeps its prefix and the chapter is the digit run right before the
// separator. Composed from the shared VerseGrammar fragments (same as the scan regexes above).
private val CITED_REF_REGEX = Regex(
    "^\\s*(.+?)\\s*($CV_DIGIT+)[$CV_SEPARATOR_CLASS]\\s*($CV_DIGIT+)" +
        "(?:\\s*[$RANGE_SEPARATOR_CLASS]\\s*($CV_DIGIT+))?\\s*$"
)

/**
 * Parses one server `versesCited` entry. Returns null when it is not a book + chapter + verse
 * citation (e.g. chapter-only "John 3"). A reversed range ("John 3:17-16") degrades to the
 * start verse only.
 */
internal fun parseCitedRef(raw: String): CitedRef? {
    val m = CITED_REF_REGEX.matchEntire(raw) ?: return null
    val book = m.groupValues[1].trim()
    val chapter = normalizeVerseDigits(m.groupValues[2]).toIntOrNull() ?: return null
    val start = normalizeVerseDigits(m.groupValues[3]).toIntOrNull() ?: return null
    val endRaw = normalizeVerseDigits(m.groupValues[4])
    val end = if (endRaw.isEmpty()) start else endRaw.toIntOrNull() ?: start
    return CitedRef(book, chapter, start, if (end < start) start else end)
}

/**
 * True when [verse] is covered by any of [refs]: exact chapter, verse within the cited
 * start..end range (inclusive -- a range such as "Romans 8:28-30" matches every verse inside it),
 * and an exact case-insensitive book match against the verse's English or localized book name.
 * The cited book is tried as-is and normalized (Traditional->Simplified, localized->English),
 * mirroring the book keys used by the fallback scan in [referencedVerses].
 */
internal fun matchesCitation(
    verse: Verse,
    refs: List<CitedRef>,
    localizedToEnglish: Map<String, String> = emptyMap(),
): Boolean {
    val verseBooks = listOfNotNull(verse.book.lowercase(), verse.localizedBook?.lowercase())
    return refs.any { ref ->
        if (verse.chapter != ref.chapter || verse.verse !in ref.verseStart..ref.verseEnd) {
            return@any false
        }
        val bookKeys = setOf(
            ref.book.lowercase(),
            normalizeBookName(normalizeTraditionalToSimplified(ref.book), localizedToEnglish)
                .lowercase(),
        )
        verseBooks.any { it in bookKeys }
    }
}

/** Verses from [verses] covered by the server [cited] strings (parsed once). */
internal fun filterByCitations(
    verses: List<Verse>,
    cited: List<String>,
    localizedToEnglish: Map<String, String> = emptyMap(),
): List<Verse> {
    val refs = cited.mapNotNull { parseCitedRef(it) }
    if (refs.isEmpty()) return emptyList()
    return verses.filter { matchesCitation(it, refs, localizedToEnglish) }
}

/**
 * Returns the verses to show as inline cards under [message]: the ones the backend reported
 * this answer actually cited.
 *
 * Prefers the server-provided [Message.versesCited] (e.g. "John 3:16"), intersecting it with
 * [Message.verses] (which carry the text) by exact book + chapter + verse (BITB-166), so
 * "John 3:16" no longer surfaces John 3:1. A cited range matches every verse inside it. When
 * [Message.versesCited] is empty (older messages, or none reported) or nothing matches, it
 * falls back to all [Message.verses] so the text is still shown. Matching is shared with
 * [referencedVerses] in VersesPanel via [filterByCitations].
 */
internal fun citedVerses(message: Message): List<Verse> {
    if (message.verses.isEmpty()) return emptyList()
    if (message.versesCited.isEmpty()) return message.verses
    // If nothing matched (e.g. citation/verse book-name mismatch) fall back to all verses
    // rather than hiding the text entirely.
    return filterByCitations(message.verses, message.versesCited).ifEmpty { message.verses }
}

/**
 * Parses a `verse://` URL and returns a [PendingVerseLink] if the URL is well-formed,
 * or null otherwise.
 *
 * URL format: `verse://<encoded-book>/<chapter>[/<verse>]`
 * The verse segment is optional; when absent the verse number defaults to 1.
 */
internal fun parseVerseLink(url: String, preferredTranslation: String?): PendingVerseLink? {
    if (!url.startsWith(VERSE_SCHEME)) return null
    val raw = url.removePrefix(VERSE_SCHEME)
    // Strip query string before positional path parsing; parse localizedBook from it.
    val (pathPart, query) = if ('?' in raw) raw.split("?", limit = 2) else listOf(raw, "")
    val localizedBook = query
        .split("&")
        .firstOrNull { it.startsWith("localizedBook=") }
        ?.removePrefix("localizedBook=")
        ?.let { runCatching { URLDecoder.decode(it, "UTF-8") }.getOrNull() }
    val parts = pathPart.split("/")
    if (parts.size < 2) return null
    val book = runCatching { URLDecoder.decode(parts[0], "UTF-8") }.getOrNull() ?: return null
    val chapter = normalizeVerseDigits(parts[1]).toIntOrNull() ?: return null
    // Verse number may be a range like "16-18", "16–18" or "16～18" — take the first number.
    val verseNumber = parts.getOrNull(2)
        ?.let { normalizeVerseDigits(it) }
        ?.split(*VerseGrammar.RANGE_SEPARATORS.toCharArray())?.firstOrNull()?.toIntOrNull() ?: 1
    return PendingVerseLink(
        book = book,
        chapter = chapter,
        verseNumber = verseNumber,
        translation = preferredTranslation,
        localizedBook = localizedBook,
    )
}

/**
 * Parses a `verse://` URL and calls [onLoadChapter] if the URL is well-formed.
 *
 * URL format: `verse://<encoded-book>/<chapter>/<verse>`
 */
internal fun handleVerseLink(
    url: String,
    preferredTranslation: String?,
    onLoadChapter: (book: String, chapter: Int, translation: String?) -> Unit,
) {
    if (!url.startsWith(VERSE_SCHEME)) return
    val raw = url.removePrefix(VERSE_SCHEME)
    // Strip query string before positional path parsing.
    val pathPart = if ('?' in raw) raw.substringBefore('?') else raw
    val parts = pathPart.split("/")
    if (parts.size < 2) return
    val book = runCatching { URLDecoder.decode(parts[0], "UTF-8") }.getOrNull() ?: return
    val chapter = parts[1].toIntOrNull() ?: return
    onLoadChapter(book, chapter, preferredTranslation)
}

/** Horizontal padding of a chat message row; subtracted from the available width (BITB-174). */
internal val BubbleRowHorizontalPadding = 12.dp

/** Floor for the bubble max width so phones keep their historical 320dp cap (BITB-174). */
internal val BubbleMinMaxWidth = 320.dp

/** Ceiling for the bubble max width so lines stay readable on large tablets (BITB-174). */
internal val BubbleMaxMaxWidth = 840.dp

/** Fraction of the available row width a bubble may occupy (BITB-174). */
internal const val BubbleWidthFraction = 0.85f

/**
 * Maximum width of a chat bubble given the [available] row width (after row padding). BITB-174.
 *
 * `available * 0.85`, raised to at least 320dp (phones unchanged), capped at 840dp, and never
 * wider than [available] itself. Infinite/unspecified input yields the 840dp cap; non-positive
 * input yields 0dp.
 */
internal fun bubbleMaxWidth(available: Dp): Dp {
    if (available == Dp.Unspecified || available == Dp.Infinity || available.value.isNaN()) {
        return BubbleMaxMaxWidth
    }
    if (available <= 0.dp) return 0.dp
    return (available * BubbleWidthFraction)
        .coerceIn(BubbleMinMaxWidth, BubbleMaxMaxWidth)
        .coerceAtMost(available)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatMessageItem(
    message: Message,
    chapterSheetState: ChapterSheetState,
    preferredTranslation: String?,
    onLoadChapter: (book: String, chapter: Int, translation: String?) -> Unit,
    onDismissSheet: () -> Unit,
    modifier: Modifier = Modifier,
    userMessage: String = "",
    onRetry: (() -> Unit)? = null,
    onFeedback: ((messageLocalId: String, rating: String, comment: String, reason: String?) -> Unit)? = null,
    feedbackGiven: String? = null,
    verseRefRegex: Regex = DEFAULT_VERSE_REF_REGEX,
    localizedToEnglish: Map<String, String> = emptyMap(),
    // BITB-119: read-aloud. `showListen` already folds in the server flag, the user
    // preference and "an offline voice exists"; the item adds finished/non-empty itself.
    showListen: Boolean = false,
    isSpeaking: Boolean = false,
    // BITB-205: reading is paused (position kept); the Listen button then offers "Resume".
    isPaused: Boolean = false,
    onToggleListen: (() -> Unit)? = null,
    // BITB-320: tap handler for the "Continue" button under an interrupted reply. Pass non-null
    // only for the latest message; null shows the note without the button.
    onContinue: (() -> Unit)? = null,
) {
    val isUser = message.role == Message.Role.USER

    // User bubble: primary colour (matches web's bg-primary-600 for user messages)
    // Assistant bubble: white surface with a subtle border (matches web's bg-white border)
    val bubbleColor = if (isUser) {
        MaterialTheme.colorScheme.primary
    } else {
        MaterialTheme.colorScheme.surface
    }
    val textColor = if (isUser) {
        MaterialTheme.colorScheme.onPrimary
    } else {
        MaterialTheme.colorScheme.onSurface
    }

    // Show the retry button when:
    //  - this is an assistant message
    //  - it is NOT currently streaming
    //  - it was flagged as an error
    val showRetry = !isUser && !message.isStreaming && message.isError

    // Render the message bubble for normal messages, and also for error messages
    // that carry explanatory text (e.g. the content-blocked / network-error copy) so
    // the user sees *why* it failed above the Retry button — not a bare button alone.
    val showBubble = !showRetry || message.content.isNotBlank()

    // Show the share button only for finished (non-streaming) assistant messages with content.
    val showShare = !isUser && !message.isStreaming && !message.isError && message.content.isNotBlank()

    val sharePrefix = stringResource(R.string.share_prefix)
    val context = LocalContext.current

    // Blinking cursor alpha — always created to respect Composable call order.
    val infiniteTransition = rememberInfiniteTransition(label = "cursor_blink")
    val cursorAlpha by infiniteTransition.animateFloat(
        initialValue = 1f,
        targetValue = 0f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 500),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "cursor_alpha",
    )

    // State for the chapter sheet opened by tapping an inline verse link in the message text.
    var pendingVerseLink by remember { mutableStateOf<PendingVerseLink?>(null) }
    val linkSheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    // BITB-205: Listen / Copy / Share rail content (assistant answers only; see BubbleRow).
    val railContent: @Composable () -> Unit = {
        MessageActionRail {
            if (showListen && onToggleListen != null) {
                ListenButton(
                    isSpeaking = isSpeaking,
                    isPaused = isPaused,
                    onClick = onToggleListen,
                )
            }
            IconButton(
                onClick = {
                    val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                    clipboard.setPrimaryClip(ClipData.newPlainText("message", message.content))
                    Toast.makeText(context, context.getString(R.string.action_copied), Toast.LENGTH_SHORT).show()
                },
            ) {
                Icon(
                    imageVector = Icons.Default.ContentCopy,
                    contentDescription = stringResource(R.string.action_copy_message),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            IconButton(
                onClick = {
                    val shareText = if (userMessage.isNotBlank()) {
                        "$sharePrefix\n\nQ: $userMessage\n\n${message.content}"
                    } else {
                        "$sharePrefix\n\n${message.content}"
                    }
                    ShareCompat.IntentBuilder(context)
                        .setType("text/plain")
                        .setText(shareText)
                        .startChooser()
                },
            ) {
                Icon(
                    imageVector = Icons.Default.Share,
                    contentDescription = stringResource(R.string.action_share_message),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }

    // BITB-174: size bubbles from the real available width instead of a phone-only 320dp cap.
    BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
        val bubbleWidthCap = bubbleMaxWidth(maxWidth - BubbleRowHorizontalPadding * 2)
        // BITB-205: Listen / Copy / Share live in a sticky rail beside the assistant bubble.
        BubbleRow(
            alignEnd = isUser,
            bubbleMaxWidth = bubbleWidthCap,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = BubbleRowHorizontalPadding, vertical = 4.dp),
            rail = if (showShare) railContent else null,
        ) {
            Column(
                modifier = Modifier
                    .widthIn(max = bubbleWidthCap)
                    .testTag("chat_bubble"),
                horizontalAlignment = if (isUser) Alignment.End else Alignment.Start,
            ) {
                if (showBubble) {
                    val bubbleModifier = if (isUser) {
                        // User bubble: filled primary, no border
                        Modifier
                            .background(
                                color = bubbleColor,
                                shape = RoundedCornerShape(
                                    topStart = 18.dp,
                                    topEnd = 18.dp,
                                    bottomStart = 18.dp,
                                    bottomEnd = 4.dp,
                                ),
                            )
                            .padding(horizontal = 16.dp, vertical = 10.dp)
                    } else {
                        // Assistant bubble: white surface with primary border — matches web card style
                        Modifier
                            .background(
                                color = bubbleColor,
                                shape = RoundedCornerShape(
                                    topStart = 4.dp,
                                    topEnd = 18.dp,
                                    bottomStart = 18.dp,
                                    bottomEnd = 18.dp,
                                ),
                            )
                            .border(
                                width = 1.dp,
                                color = MaterialTheme.colorScheme.primary.copy(alpha = 0.15f),
                                shape = RoundedCornerShape(
                                    topStart = 4.dp,
                                    topEnd = 18.dp,
                                    bottomStart = 18.dp,
                                    bottomEnd = 18.dp,
                                ),
                            )
                            .padding(horizontal = 16.dp, vertical = 10.dp)
                    }

                    Box(modifier = bubbleModifier) {
                        when {
                            // (a) Waiting for the first chunk — show animated typing dots
                            !isUser && message.isStreaming && message.content.isEmpty() -> {
                                TypingIndicator()
                            }

                            // (b) Streaming with partial content — show text + blinking cursor
                            !isUser && message.isStreaming && message.content.isNotEmpty() -> {
                                Row(verticalAlignment = Alignment.Bottom) {
                                    SelectionContainer {
                                        Text(
                                            text = message.content,
                                            style = MaterialTheme.typography.bodyLarge,
                                            color = textColor,
                                        )
                                    }
                                    Text(
                                        text = "▌",
                                        style = MaterialTheme.typography.bodyLarge,
                                        color = textColor,
                                        modifier = Modifier.alpha(cursorAlpha),
                                    )
                                }
                            }

                            // (c) Finished assistant message — render as Markdown with tappable verse refs.
                            !isUser -> {
                                val bodyMedium = MaterialTheme.typography.bodyMedium
                                // Amber colour for verse links — matches web's amber-600 link colour
                                val amberColor = MaterialTheme.colorScheme.tertiary
                                val imageLoader = remember(context) { blockedImageLoader(context) }
                                MarkdownText(
                                    markdown = injectVerseQuoteHighlights(
                                        injectVerseLinks(
                                            message.content,
                                            verseRefRegex,
                                            message.verses,
                                            localizedToEnglish,
                                        ),
                                    ),
                                    style = bodyMedium.copy(color = MaterialTheme.colorScheme.onSurface),
                                    linkColor = amberColor,
                                    isTextSelectable = true,
                                    // Answers never load outside images (BITB-485).
                                    imageLoader = imageLoader,
                                    // MUST stay true: compose-markdowntext is built on Markwon, whose
                                    // softBreakAddsNewLine default flipped from true (0.5.x) to false (0.7.x).
                                    // With false, single newlines in assistant messages collapse into one
                                    // paragraph, breaking existing chat formatting. Do not remove. (BITB-135)
                                    enableSoftBreakAddsNewLine = true,
                                    onLinkClicked = { url ->
                                        val parsed = parseVerseLink(url, preferredTranslation)
                                        if (parsed != null) {
                                            // Reset chapter state so VerseDetailBottomSheet always gets a fresh load.
                                            onDismissSheet()
                                            pendingVerseLink = parsed
                                            onLoadChapter(parsed.book, parsed.chapter, parsed.translation)
                                        }
                                    },
                                    beforeSetMarkdown = { _, spanned ->
                                        if (spanned is Spannable) {
                                            applyQuoteHighlights(spanned)
                                        }
                                    },
                                )
                            }

                            // (d) User message — plain text bubble, selectable so the
                            // question text can be copied manually (matches assistant text).
                            else -> {
                                // The default selection highlight is derived from the primary
                                // colour, which is also this bubble's background — so a selection
                                // would be nearly invisible. Pick a highlight that contrasts with
                                // the bubble in both themes: dark when the text is light, light
                                // when the text is dark, keeping the selected text readable.
                                val selectionHighlight =
                                    if (textColor.luminance() > 0.5f) Color.Black else Color.White
                                val bubbleSelectionColors = remember(selectionHighlight) {
                                    TextSelectionColors(
                                        handleColor = selectionHighlight,
                                        backgroundColor = selectionHighlight.copy(alpha = 0.4f),
                                    )
                                }
                                CompositionLocalProvider(
                                    LocalTextSelectionColors provides bubbleSelectionColors,
                                ) {
                                    SelectionContainer {
                                        Text(
                                            text = message.content,
                                            style = MaterialTheme.typography.bodyLarge,
                                            color = textColor,
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                // Copy button for user messages — one-tap copy of the prompt text (BITB-047).
                if (isUser && message.content.isNotBlank()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.End,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconButton(
                            onClick = {
                                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                clipboard.setPrimaryClip(ClipData.newPlainText("question", message.content))
                                Toast.makeText(context, context.getString(R.string.action_copied), Toast.LENGTH_SHORT).show()
                            },
                        ) {
                            Icon(
                                imageVector = Icons.Default.ContentCopy,
                                contentDescription = stringResource(R.string.action_copy_message),
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }

                // Inline scripture cards — show the actual text of the verses the backend cited
                // for this answer, directly under the message (matching the web's verse cards),
                // so the verse text is visible without opening the top-bar Verses panel.
                if (!isUser && !message.isStreaming && !message.isError) {
                    val cited = citedVerses(message)
                    if (cited.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(6.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            cited.forEach { verse ->
                                InlineVerseCard(
                                    verse = verse,
                                    preferredTranslation = preferredTranslation,
                                    chapterState = chapterSheetState,
                                    onLoadChapter = onLoadChapter,
                                    onDismissSheet = onDismissSheet,
                                    modifier = Modifier.fillMaxWidth(),
                                )
                            }
                        }
                    }
                }

                // Action row — feedback only. Listen / Copy / Share moved to the side rail (BITB-205).
                val showFeedback = message.role == Message.Role.ASSISTANT
                    && !message.isStreaming
                    && message.messageId.isNotBlank()
                    && onFeedback != null

                if (showFeedback) {
                    FeedbackControls(
                        feedbackGiven = feedbackGiven,
                        onSubmit = { rating, comment, reason -> onFeedback!!(message.id, rating, comment, reason) },
                    )
                }

                // Inline Retry button for error assistant messages
                if (showRetry && onRetry != null) {
                    Spacer(modifier = Modifier.height(4.dp))
                    OutlinedButton(
                        onClick = onRetry,
                    ) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = null,
                            modifier = Modifier.padding(end = 4.dp),
                        )
                        Text(text = stringResource(R.string.action_retry))
                    }
                }

                // BITB-320: the stream dropped mid-reply; keep the text, offer Continue.
                if (!isUser && !message.isStreaming && !message.isError && message.isInterrupted) {
                    InterruptedNote(onContinue = onContinue)
                }

            }
        }
    }

    // Chapter bottom sheet — opened when the user taps an inline verse link in the message text.
    // We synthesise a minimal Verse object so VerseDetailBottomSheet can highlight the target verse.
    pendingVerseLink?.let { link ->
        // Build a synthetic Verse from the link so VerseDetailBottomSheet can highlight it.
        val syntheticVerse = buildSyntheticVerse(link, chapterSheetState)
        VerseDetailBottomSheet(
            verse = syntheticVerse,
            preferredTranslation = link.translation,
            chapterState = chapterSheetState,
            onLoadChapter = onLoadChapter,
            sheetState = linkSheetState,
            onDismiss = {
                pendingVerseLink = null
                onDismissSheet()
            },
        )
    }
}

/**
 * BITB-320: inline "This response was interrupted" note with a **Continue** button.
 * The note is a polite live region so TalkBack announces it; the button keeps a 48dp touch target.
 * [onContinue] null hides the button (only the latest message offers it).
 */
@Composable
internal fun InterruptedNote(
    onContinue: (() -> Unit)?,
    modifier: Modifier = Modifier,
) {
    Column(modifier = modifier.padding(top = 4.dp)) {
        Text(
            text = stringResource(R.string.chat_interrupted_note),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
        )
        if (onContinue != null) {
            OutlinedButton(
                onClick = onContinue,
                modifier = Modifier.heightIn(min = 48.dp),
            ) {
                Text(text = stringResource(R.string.chat_continue_button))
            }
        }
    }
}

/**
 * BITB-119 / BITB-205: Listen / Pause / Resume control. One button whose icon, accessible name
 * and state description follow the three states: idle (speaker), playing (pause icon) and
 * paused (play icon). 48dp minimum touch target comes from [IconButton].
 */
@Composable
internal fun ListenButton(
    isSpeaking: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    isPaused: Boolean = false,
) {
    val label = stringResource(
        when {
            isSpeaking -> R.string.action_pause_listening
            isPaused -> R.string.action_resume_listening
            else -> R.string.action_listen
        },
    )
    val stateText = stringResource(
        when {
            isSpeaking -> R.string.state_listening
            isPaused -> R.string.state_paused_listening
            else -> R.string.state_not_listening
        },
    )
    IconButton(
        onClick = onClick,
        modifier = modifier
            .testTag("listen_button")
            .semantics { stateDescription = stateText },
    ) {
        Icon(
            imageVector = when {
                isSpeaking -> Icons.Default.Pause
                isPaused -> Icons.Default.PlayArrow
                else -> Icons.AutoMirrored.Filled.VolumeUp
            },
            contentDescription = label,
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Vertical Listen / Copy / Share column shown beside a finished assistant answer (BITB-205). */
@Composable
internal fun MessageActionRail(content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier = Modifier.testTag("message_action_rail"),
        horizontalAlignment = Alignment.CenterHorizontally,
        content = content,
    )
}

/** Gap kept between the pinned rail and the viewport edges (BITB-205). */
internal val RailViewportMargin = 8.dp

/**
 * BITB-205: window-space bounds of the scrolling message list, provided by `ChatScreen` so each
 * answer can pin its action rail inside the visible area. Values are Compose state read only in
 * the layout (placement) phase, so scrolling re-places rails without recomposing messages.
 */
internal class ChatViewportBounds {
    var top by mutableStateOf(0f)
    var bottom by mutableStateOf(Float.POSITIVE_INFINITY)
}

/** Null (previews / tests / non-list hosts) means the rail simply sits at the top of its answer. */
internal val LocalChatViewportBounds = staticCompositionLocalOf<ChatViewportBounds?> { null }

/**
 * Y offset (px, relative to the item's top) at which an answer's action rail is placed so it
 * stays visible while the answer is partly on screen (BITB-205).
 *
 * The rail is pinned [marginPx] below the viewport top and clamped to the answer: never above
 * its top edge nor below its bottom edge. It is also kept above `viewportBottom - marginPx`
 * when the answer's top is already inside a short viewport. A rail taller than the answer
 * (nothing to slide through) stays at 0.
 */
internal fun stickyRailOffset(
    itemTop: Float,
    itemHeight: Float,
    railHeight: Float,
    viewportTop: Float,
    viewportBottom: Float,
    marginPx: Float,
): Float {
    val maxOffset = itemHeight - railHeight
    if (maxOffset <= 0f) return 0f
    val pinned = (viewportTop + marginPx - itemTop).coerceIn(0f, maxOffset)
    val bottomLimit = viewportBottom - marginPx - railHeight - itemTop
    return min(pinned, max(bottomLimit, 0f))
}

/**
 * Lays out a chat bubble ([content]) and, for finished assistant answers, an action [rail]
 * beside it on the end side (right in LTR, left in RTL). The bubble is capped at
 * [bubbleMaxWidth] (BITB-174) and shrinks only as far as needed to leave room for the rail.
 * The rail's vertical offset is computed in the placement phase from [stickyRailOffset].
 */
@Composable
private fun BubbleRow(
    alignEnd: Boolean,
    bubbleMaxWidth: Dp,
    modifier: Modifier = Modifier,
    rail: (@Composable () -> Unit)? = null,
    content: @Composable () -> Unit,
) {
    val viewport = LocalChatViewportBounds.current
    val marginPx = with(LocalDensity.current) { RailViewportMargin.toPx() }
    var itemTop by remember { mutableStateOf(0f) }
    val tracksViewport = rail != null && viewport != null
    Layout(
        content = {
            Box { content() }
            if (rail != null) Box { rail() }
        },
        modifier = if (tracksViewport) {
            modifier.onGloballyPositioned { itemTop = it.positionInWindow().y }
        } else {
            modifier
        },
    ) { measurables, constraints ->
        val rtl = layoutDirection == LayoutDirection.Rtl
        val railPlaceable = measurables.getOrNull(1)?.measure(Constraints())
        val railWidth = railPlaceable?.width ?: 0
        val bubbleMax = min(bubbleMaxWidth.roundToPx(), constraints.maxWidth - railWidth).coerceAtLeast(0)
        val bubble = measurables[0].measure(Constraints(maxWidth = bubbleMax))
        val width = constraints.maxWidth
        val height = max(bubble.height, railPlaceable?.height ?: 0)
        layout(width, height) {
            // Position as if LTR, then mirror for RTL.
            val bubbleX = if (alignEnd) width - bubble.width else 0
            fun mirrored(x: Int, w: Int) = if (rtl) width - x - w else x
            bubble.place(mirrored(bubbleX, bubble.width), 0)
            if (railPlaceable != null) {
                val offset = if (viewport != null) {
                    stickyRailOffset(
                        itemTop = itemTop,
                        itemHeight = height.toFloat(),
                        railHeight = railPlaceable.height.toFloat(),
                        viewportTop = viewport.top,
                        viewportBottom = viewport.bottom,
                        marginPx = marginPx,
                    ).roundToInt()
                } else {
                    0
                }
                railPlaceable.place(mirrored(bubbleX + bubble.width, railWidth), offset)
            }
        }
    }
}

/**
 * Highlights quoted scripture passages with amber background + italic serif styling,
 * matching the web's `bg-amber-50 italic font-serif` look.
 *
 * Each [QUOTE_HIGHLIGHT_REGEX] match gets a set of standard inline spans
 * ([BackgroundColorSpan], [ForegroundColorSpan], [StyleSpan], [TypefaceSpan]). Unlike a
 * [android.text.style.ReplacementSpan], these are laid out by the platform's normal text
 * engine, so a long quote **wraps across lines** instead of being measured as one
 * unbreakable unit and clipped at the bubble's right edge. The amber background follows the
 * text onto each wrapped line. This is language-agnostic — the regex already matches
 * straight, curly, German, guillemet and CJK quote pairs.
 */
internal fun applyQuoteHighlights(spanned: Spannable) {
    QUOTE_HIGHLIGHT_REGEX.findAll(spanned).forEach { match ->
        val start = match.range.first
        val end = match.range.last + 1
        spanned.setSpan(
            BackgroundColorSpan(0xFFFFFBEB.toInt()),
            start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE,
        )
        spanned.setSpan(
            ForegroundColorSpan(0xFF78350F.toInt()),
            start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE,
        )
        spanned.setSpan(
            StyleSpan(Typeface.ITALIC),
            start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE,
        )
        spanned.setSpan(
            TypefaceSpan("serif"),
            start, end, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE,
        )
    }
}

/**
 * Builds a [Verse] stub from a [PendingVerseLink].
 *
 * If the chapter has already loaded successfully we attempt to pull the actual verse text from
 * [chapterState]; otherwise we fall back to a placeholder so the sheet can still be shown.
 */
private fun buildSyntheticVerse(link: PendingVerseLink, chapterState: ChapterSheetState): Verse {
    val actualText = if (chapterState is ChapterSheetState.Success) {
        chapterState.response.verses
            .firstOrNull { it.verseNumber == link.verseNumber }
            ?.text
            ?: ""
    } else {
        ""
    }
    val translation = link.translation
        ?: if (chapterState is ChapterSheetState.Success) chapterState.response.translation ?: "KJV" else "KJV"
    // Prefer the link's localized name (available immediately on tap); backstop from the
    // chapter response once it loads.
    val localizedBook = link.localizedBook
        ?: (chapterState as? ChapterSheetState.Success)?.response?.localizedBook
    return Verse(
        book = link.book,
        chapter = link.chapter,
        verse = link.verseNumber,
        text = actualText,
        translation = translation,
        localizedBook = localizedBook,
    )
}
