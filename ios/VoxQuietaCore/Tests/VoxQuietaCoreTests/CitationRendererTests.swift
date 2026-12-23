import XCTest
@testable import VoxQuietaCore

/// One cross-language rendering case. `cite` is the exact span text the server would emit
/// (reference strings are taken from tests/fixtures/verse_reference_corpus.json where one exists);
/// `prefix` / `suffix` are the surrounding message text.
private struct CitationCase {
    let language: String
    let prefix: String
    let cite: String
    let suffix: String
    let book: String
    let chapter: Int
    let verse: Int
    let verseEnd: Int?

    var message: String { return prefix + cite + suffix }

    var span: CitationSpan {
        return CitationSpan(
            text: cite,
            start: nil,
            end: nil,
            occurrence: 0,
            book: book,
            chapter: chapter,
            verse: verse,
            verseEnd: verseEnd
        )
    }
}

private let languages = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

private let cases: [CitationCase] = [
    // English: plain, parenthesized, bracketed, range, numbered book.
    CitationCase(language: "en", prefix: "As ", cite: "John 3:16", suffix: " says, God so loved the world.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "en", prefix: "See (", cite: "John 3:16", suffix: ") for more.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "en", prefix: "[", cite: "Psalm 23:1", suffix: "] is a comfort.", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    CitationCase(language: "en", prefix: "Read ", cite: "Romans 8:28-30", suffix: " today.", book: "Romans", chapter: 8, verse: 28, verseEnd: 30),
    CitationCase(language: "en", prefix: "In ", cite: "1 Corinthians 13:4", suffix: " love is patient.", book: "1 Corinthians", chapter: 13, verse: 4, verseEnd: nil),
    // Italian.
    CitationCase(language: "it", prefix: "Come dice ", cite: "Giovanni 3:16", suffix: ", Dio ha tanto amato il mondo.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "it", prefix: "[", cite: "Salmo 23:1", suffix: "]", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    // German: comma separators, numbered books with a dot.
    CitationCase(language: "de", prefix: "Das steht in ", cite: "Römer 13,1-2", suffix: " geschrieben.", book: "Romans", chapter: 13, verse: 1, verseEnd: 2),
    CitationCase(language: "de", prefix: "Siehe ", cite: "Johannes 3,16", suffix: ".", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "de", prefix: "Siehe ", cite: "1. Mose 1:1", suffix: " und mehr.", book: "Genesis", chapter: 1, verse: 1, verseEnd: nil),
    // Spanish.
    CitationCase(language: "es", prefix: "Recuerda la palabra de ", cite: "Isaías 41:10", suffix: " hoy.", book: "Isaiah", chapter: 41, verse: 10, verseEnd: nil),
    CitationCase(language: "es", prefix: "(", cite: "Juan 3:16", suffix: ")", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    // French: comma separator.
    CitationCase(language: "fr", prefix: "Voir ", cite: "Jean 3,16", suffix: " maintenant.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    // Portuguese.
    CitationCase(language: "pt", prefix: "Leia ", cite: "João 3:16", suffix: " com calma.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    // Arabic (RTL, Arabic-Indic digits).
    CitationCase(language: "ar", prefix: "قال الإنجيل في ", cite: "يوحنا ٣:١٦", suffix: " إن الله أحب العالم.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "ar", prefix: "(", cite: "المزامير 23:1", suffix: ")", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    // Russian: numbered book, guillemets before the reference.
    CitationCase(language: "ru", prefix: "Читайте ", cite: "1 Коринфянам 13:4", suffix: " сегодня.", book: "1 Corinthians", chapter: 13, verse: 4, verseEnd: nil),
    CitationCase(language: "ru", prefix: "«Любовь»", cite: "Иоанна 3:16", suffix: ".", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    // Chinese: no space after the book, fullwidth punctuation and digits, ranges.
    CitationCase(language: "zh", prefix: "请阅读", cite: "约翰福音10:28", suffix: "来获得鼓励", book: "John", chapter: 10, verse: 28, verseEnd: nil),
    CitationCase(language: "zh", prefix: "（", cite: "诗篇23：1", suffix: "）", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    CitationCase(language: "zh", prefix: "「", cite: "约翰福音3：16", suffix: "」", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "zh", prefix: "", cite: "马太福音5：3～12", suffix: "。", book: "Matthew", chapter: 5, verse: 3, verseEnd: 12),
    CitationCase(language: "zh", prefix: "见", cite: "约翰福音３：１６", suffix: "。", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    // Hindi (Devanagari digits and Latin digits).
    CitationCase(language: "hi", prefix: "आज पढ़ें ", cite: "यूहन्ना ५:२४", suffix: " में।", book: "John", chapter: 5, verse: 24, verseEnd: nil),
    CitationCase(language: "hi", prefix: "देखें ", cite: "रोमियों 12:1-2", suffix: " में।", book: "Romans", chapter: 12, verse: 1, verseEnd: 2),
    // Korean: no space or a space, fullwidth colon.
    CitationCase(language: "ko", prefix: "읽어보세요 ", cite: "요한복음 3:16", suffix: " 말씀입니다.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    CitationCase(language: "ko", prefix: "", cite: "요한복음 3：16", suffix: "", book: "John", chapter: 3, verse: 16, verseEnd: nil),
]

final class CitationRendererTests: XCTestCase {
    private func john316(occurrence: Int = 0) -> CitationSpan {
        return CitationSpan(text: "John 3:16", occurrence: occurrence, book: "John", chapter: 3, verse: 16)
    }

    private func assertNoLoss(_ message: String, _ segments: [MessageSegment], file: StaticString = #filePath, line: UInt = #line) {
        let joined = segments.map { $0.displayText }.joined()
        XCTAssertEqual(joined, message, "segments must reassemble to the message exactly", file: file, line: line)
    }

    // MARK: Cross-language

    func testCasesCoverAllElevenLanguages() {
        let covered = Set(cases.map { $0.language })
        XCTAssertEqual(covered, Set(languages))
    }

    func testEveryLanguageCaseProducesExactlyOneCitationSegment() {
        for item in cases {
            let message = item.message
            let segments = CitationRenderer.segments(for: message, citations: [item.span])

            var expected: [(Bool, String)] = []
            if !item.prefix.isEmpty { expected.append((false, item.prefix)) }
            expected.append((true, item.cite))
            if !item.suffix.isEmpty { expected.append((false, item.suffix)) }

            let actual = segments.map { ($0.isCitation, $0.displayText) }
            XCTAssertEqual(actual.count, expected.count, "[\(item.language)] \(message)")
            for (index, pair) in expected.enumerated() where index < actual.count {
                XCTAssertEqual(actual[index].0, pair.0, "[\(item.language)] kind of segment \(index)")
                XCTAssertEqual(actual[index].1, pair.1, "[\(item.language)] text of segment \(index)")
            }
            assertNoLoss(message, segments)

            let citations = segments.filter { $0.isCitation }
            guard citations.count == 1 else {
                XCTFail("[\(item.language)] expected 1 citations, got \(citations.count)")
                continue
            }
            if case .citation(let reference, let text, let range) = citations[0] {
                XCTAssertEqual(reference.book, item.book, "[\(item.language)]")
                XCTAssertEqual(reference.chapter, item.chapter, "[\(item.language)]")
                XCTAssertEqual(reference.verse, item.verse, "[\(item.language)]")
                XCTAssertEqual(reference.verseEnd, item.verseEnd, "[\(item.language)]")
                XCTAssertEqual(String(message[range]), item.cite, "[\(item.language)] range slices the span text")
                XCTAssertEqual(text, item.cite, "[\(item.language)]")
            }
        }
    }

    func testRenderedTextIsAlwaysTheMessagesOwnTextNotTheSpans() {
        // Version-faithfulness: the renderer never substitutes verse text. The displayed text
        // is the message (already in the user's translation); a span only marks a region.
        let kjv = "Jesus said: For God so loved the world (John 3:16)."
        let web = "Jesus said: God so loved the world (John 3:16)."
        for message in [kjv, web] {
            let segments = CitationRenderer.segments(for: message, citations: [john316()])
            assertNoLoss(message, segments)
            XCTAssertEqual(segments.filter { $0.isCitation }.count, 1)
        }
    }

    // MARK: Offsets and Unicode

    func testBogusOffsetsFallBackToTextSearch() {
        let message = "Read John 3:16 now."
        let span = CitationSpan(text: "John 3:16", start: 999, end: 5, occurrence: 0, book: "John", chapter: 3, verse: 16)
        let segments = CitationRenderer.segments(for: message, citations: [span])
        XCTAssertEqual(segments.map { $0.displayText }, ["Read ", "John 3:16", " now."])
    }

    func testSurrogatePairsAndEmojiBeforeSpan() {
        let prefixes = [
            "🙏 ",
            "🙏🏽 Pray: ",
            "👨‍👩‍👧‍👦 Family: ",
            "🇮🇹🇩🇪 flags ",
            "𝔘𝔫𝔦𝔠𝔬𝔡𝔢 ",
            "e\u{0301} combining ",
        ]
        for prefix in prefixes {
            let message = prefix + "John 3:16" + " amen"
            // UTF-16 offsets as the server would send them.
            let utf16Start = prefix.utf16.count
            let span = CitationSpan(
                text: "John 3:16",
                start: utf16Start,
                end: utf16Start + 9,
                occurrence: 0,
                book: "John",
                chapter: 3,
                verse: 16
            )
            let segments = CitationRenderer.segments(for: message, citations: [span])
            XCTAssertEqual(segments.map { $0.displayText }, [prefix, "John 3:16", " amen"], prefix)
            assertNoLoss(message, segments)
        }
    }

    // MARK: Server offsets (BITB-422)

    private func offsetSpan(
        _ text: String,
        _ start: Int?,
        _ end: Int?,
        occurrence: Int = 0,
        book: String = "John"
    ) -> CitationSpan {
        return CitationSpan(text: text, start: start, end: end, occurrence: occurrence, book: book, chapter: 3, verse: 16)
    }

    /// UTF-16 offset ranges of the linked copies, so tests assert WHICH copy is linked.
    private func linked(_ message: String, _ spans: [CitationSpan], file: StaticString = #filePath, line: UInt = #line) -> [Range<Int>] {
        let segments = CitationRenderer.segments(for: message, citations: spans)
        assertNoLoss(message, segments, file: file, line: line)
        var result: [Range<Int>] = []
        for segment in segments {
            if case .citation(_, _, let range) = segment {
                result.append(range.lowerBound.utf16Offset(in: message)..<range.upperBound.utf16Offset(in: message))
            }
        }
        return result
    }

    func testOffsetsLinkTheCopyTheServerAcceptedNotTheSkippedOne() {
        // Offsets as returned by api `extract_citation_spans`: all occurrence 0.
        let scenarios: [(String, Int, Int)] = [
            ("Use `John 3:16` or John 3:16.", 19, 28),
            ("[John 3:16](https://e.org) then John 3:16.", 32, 41),
            ("<!-- note John 3:16 --> then John 3:16.", 29, 38),
            ("_John 3:16_ and John 3:16", 16, 25),
            ("abcJohn 3:16 John 3:16", 13, 22),
            ("```\nJohn 3:16\n```\nThen John 3:16.", 23, 32),
        ]
        for (message, start, end) in scenarios {
            XCTAssertEqual(linked(message, [offsetSpan("John 3:16", start, end)]), [start..<end], message)
        }
    }

    func testBoldCopyThenPlainCopyLinksBoth() {
        let message = "**John 3:16** says love. Later, John 3:16 again."
        let spans = [offsetSpan("John 3:16", 2, 11), offsetSpan("John 3:16", 32, 41, occurrence: 1)]
        XCTAssertEqual(linked(message, spans), [2..<11, 32..<41])
    }

    func testGluedDigitsKeepBothLinks() {
        let message = "John 3:161 John 3:16"
        let spans = [offsetSpan("John 3:161", 0, 10), offsetSpan("John 3:16", 11, 20)]
        XCTAssertEqual(linked(message, spans), [0..<10, 11..<20])
    }

    func testSkippedCodeSpanCopyInAllElevenLanguages() {
        XCTAssertEqual(Set(cases.map { $0.language }), Set(languages))
        for item in cases {
            let lead = "`" + item.cite + "` " + item.prefix
            let message = lead + item.cite + item.suffix
            let start = lead.utf16.count
            let end = start + item.cite.utf16.count
            let span = offsetSpan(item.cite, start, end, book: item.book)
            XCTAssertEqual(linked(message, [span]), [start..<end], "[\(item.language)] \(message)")
        }
    }

    func testSkippedCopyAfterSurrogateAndCombiningPrefixes() {
        for prefix in ["🙏 ", "👨‍👩‍👧‍👦 ", "🇮🇹🇩🇪 ", "𝔘𝔫𝔦 ", "e\u{0301} "] {
            let lead = prefix + "`John 3:16` "
            let message = lead + "John 3:16 amen"
            let start = lead.utf16.count
            XCTAssertEqual(linked(message, [offsetSpan("John 3:16", start, start + 9)]), [start..<start + 9], prefix)
        }
    }

    func testCorruptOffsetsFallBackToTextAndOccurrence() {
        let message = "John 3:16 and John 3:16."
        let offsets: [(Int?, Int?)] = [
            (-1, 8), (-9, -1), (5, 5), (23, 14), (14, 999), (999, 1008), (0, Int.max), (Int.max, Int.max),
            (Int.min, Int.max), (14, nil), (nil, 23), (nil, nil), (13, 22), (15, 24),
        ]
        for (start, end) in offsets {
            let span = offsetSpan("John 3:16", start, end, occurrence: 1)
            XCTAssertEqual(linked(message, [span]), [14..<23], "\(String(describing: start)) \(String(describing: end))")
        }
    }

    func testOffsetsInsideASurrogatePairFallBack() {
        let before = "🙏John 3:16"
        XCTAssertEqual(linked(before, [offsetSpan("John 3:16", 1, 10)]), [2..<11])
        XCTAssertEqual(linked(before, [offsetSpan("John 3:16", 1, 11)]), [2..<11])
        let after = "John 3:16🙏"
        XCTAssertEqual(linked(after, [offsetSpan("John 3:16", 0, 10)]), [0..<9])
    }

    func testOffsetsEndingInsideAGraphemeClusterAreUsed() {
        // A combining mark, matra or haraka right after the last digit joins it in one grapheme.
        let scenarios = [("John 3:16", "\u{0301}"), ("यूहन्ना ५:२४", "\u{093E}"), ("يوحنا ٣:١٦", "\u{064E}")]
        for (cite, mark) in scenarios {
            let message = cite + mark + " x"
            let segments = CitationRenderer.segments(for: message, citations: [offsetSpan(cite, 0, cite.utf16.count)])
            guard segments.count == 2, case .citation(_, let text, _) = segments[0] else {
                XCTFail("expected citation then text for \(cite)")
                continue
            }
            XCTAssertEqual(Array(text.unicodeScalars), Array(cite.unicodeScalars), cite)
            let joined = segments.map { $0.displayText }.joined()
            XCTAssertEqual(Array(joined.unicodeScalars), Array(message.unicodeScalars), cite)
        }
    }

    func testCanonicallyEquivalentButDifferentCodeUnitsDoNotVerify() {
        let message = "Voir Joa\u{0303}o 3:16 ok"
        let text = "Jo\u{00E3}o 3:16"
        let span = offsetSpan(text, 5, 5 + "Joa\u{0303}o 3:16".utf16.count)
        XCTAssertEqual(linked(message, [span]), [])
    }

    func testFallbackSpanAnchorsOnTheVerifiedSameTextSpan() {
        // The server skipped the code span, so occurrence 0 is the second literal copy.
        let message = "`John 3:16` John 3:16 John 3:16 and 1 John 3:16"
        let verified = offsetSpan("John 3:16", 12, 21)
        let fallback = offsetSpan("John 3:16", nil, nil, occurrence: 1)
        let numbered = offsetSpan("1 John 3:16", 36, 47, book: "1 John")
        let orderings = [
            [verified, fallback, numbered], [verified, numbered, fallback], [fallback, verified, numbered],
            [fallback, numbered, verified], [numbered, verified, fallback], [numbered, fallback, verified],
        ]
        for spans in orderings {
            XCTAssertEqual(linked(message, spans), [12..<21, 22..<31, 36..<47])
        }
    }

    func testFallbackSpanSkipsAVerifiedLongerReference() {
        let message = "1 John 3:16 and John 3:16"
        let numbered = offsetSpan("1 John 3:16", 0, 11, book: "1 John")
        let plain = offsetSpan("John 3:16", nil, nil)
        for spans in [[numbered, plain], [plain, numbered]] {
            XCTAssertEqual(linked(message, spans), [0..<11, 16..<25])
        }
    }

    func testOverlappingVerifiedSpansKeepTheLongerOne() {
        let message = "John 3:16-17 and John 3:16"
        let short = offsetSpan("John 3:16", 0, 9)
        let long = offsetSpan("John 3:16-17", 0, 12)
        for spans in [[short, long], [long, short]] {
            // The dropped verified span must not fall back to the later copy.
            XCTAssertEqual(linked(message, spans), [0..<12])
        }
    }

    func testDuplicateVerifiedSpanDoesNotLinkASecondCopy() {
        let span = offsetSpan("John 3:16", 0, 9)
        XCTAssertEqual(linked("John 3:16 John 3:16", [span, span]), [0..<9])
    }

    func testVerifiedSpanIgnoresOccurrence() {
        let message = "Read John 3:16 now."
        XCTAssertEqual(linked(message, [offsetSpan("John 3:16", 5, 14, occurrence: -1)]), [5..<14])
        XCTAssertEqual(linked(message, [offsetSpan("John 3:16", 5, 14, occurrence: 7)]), [5..<14])
        XCTAssertEqual(linked(message, [offsetSpan("John 3:16", nil, nil, occurrence: -1)]), [])
    }

    // MARK: Occurrence

    func testRepeatedTextUsesOccurrence() {
        let message = "John 3:16 first and again John 3:16 last"
        let second = CitationRenderer.segments(for: message, citations: [john316(occurrence: 1)])
        XCTAssertEqual(second.map { $0.displayText }, ["John 3:16 first and again ", "John 3:16", " last"])
        XCTAssertEqual(second.map { $0.isCitation }, [false, true, false])

        let first = CitationRenderer.segments(for: message, citations: [john316(occurrence: 0)])
        XCTAssertEqual(first.map { $0.displayText }, ["John 3:16", " first and again John 3:16 last"])
        XCTAssertEqual(first.map { $0.isCitation }, [true, false])

        let both = CitationRenderer.segments(for: message, citations: [john316(occurrence: 0), john316(occurrence: 1)])
        XCTAssertEqual(both.map { $0.isCitation }, [true, false, true, false])
        assertNoLoss(message, both)
    }

    func testSpansGivenOutOfOrderAreSorted() {
        let message = "John 3:16 then Psalm 23:1."
        let psalm = CitationSpan(text: "Psalm 23:1", occurrence: 0, book: "Psalms", chapter: 23, verse: 1)
        let segments = CitationRenderer.segments(for: message, citations: [psalm, john316()])
        XCTAssertEqual(segments.map { $0.displayText }, ["John 3:16", " then ", "Psalm 23:1", "."])
        XCTAssertEqual(segments.map { $0.isCitation }, [true, false, true, false])
    }

    func testRepeatedCjkTextUsesOccurrence() {
        let message = "约翰福音3：16很重要。再读约翰福音3：16。"
        let span = CitationSpan(text: "约翰福音3：16", occurrence: 1, book: "John", chapter: 3, verse: 16)
        let segments = CitationRenderer.segments(for: message, citations: [span])
        XCTAssertEqual(segments.map { $0.displayText }, ["约翰福音3：16很重要。再读", "约翰福音3：16", "。"])
        XCTAssertEqual(segments.map { $0.isCitation }, [false, true, false])
    }

    // MARK: Absent and corrupt spans

    func testAbsentAndEmptyCitationsGiveOnePlainSegment() {
        let message = "Read John 3:16 now."
        XCTAssertEqual(CitationRenderer.segments(for: message, citations: nil), [.text(message)])
        XCTAssertEqual(CitationRenderer.segments(for: message, citations: []), [.text(message)])
        XCTAssertEqual(CitationRenderer.segments(for: "", citations: [john316()]), [])
        XCTAssertEqual(CitationRenderer.segments(for: "", citations: nil), [])
    }

    func testOccurrencePastEndDegradesToPlainText() {
        let message = "Read John 3:16 now."
        let segments = CitationRenderer.segments(for: message, citations: [john316(occurrence: 1)])
        XCTAssertEqual(segments, [.text(message)])
        let negative = CitationRenderer.segments(for: message, citations: [john316(occurrence: -1)])
        XCTAssertEqual(negative, [.text(message)])
    }

    func testTextNotFoundOrEmptyDegradesToPlainText() {
        let message = "Read John 3:16 now."
        let missing = CitationSpan(text: "Mark 1:1", occurrence: 0, book: "Mark", chapter: 1, verse: 1)
        let empty = CitationSpan(text: "", occurrence: 0, book: "x", chapter: 1, verse: 1)
        XCTAssertEqual(CitationRenderer.segments(for: message, citations: [missing, empty]), [.text(message)])
    }

    func testCorruptSpansDoNotDisturbValidOnes() {
        let message = "Read John 3:16 now."
        let missing = CitationSpan(text: "Mark 1:1", occurrence: 0, book: "Mark", chapter: 1, verse: 1)
        let segments = CitationRenderer.segments(for: message, citations: [missing, john316(), john316(occurrence: 5)])
        XCTAssertEqual(segments.map { $0.displayText }, ["Read ", "John 3:16", " now."])
        XCTAssertEqual(segments.filter { $0.isCitation }.count, 1)
    }

    func testOverlappingSpansKeepTheLongerOneAndNeverDuplicateText() {
        let message = "Read John 3:16-17 now."
        let short = CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16)
        let long = CitationSpan(text: "John 3:16-17", occurrence: 0, book: "John", chapter: 3, verse: 16, verseEnd: 17)
        for ordering in [[short, long], [long, short]] {
            let segments = CitationRenderer.segments(for: message, citations: ordering)
            XCTAssertEqual(segments.map { $0.displayText }, ["Read ", "John 3:16-17", " now."])
            assertNoLoss(message, segments)
        }
    }

    func testPartiallyOverlappingSpansDropTheLaterOne() {
        let message = "abcdef"
        let first = CitationSpan(text: "abcd", occurrence: 0, book: "a", chapter: 1, verse: 1)
        let second = CitationSpan(text: "cdef", occurrence: 0, book: "b", chapter: 1, verse: 1)
        let segments = CitationRenderer.segments(for: message, citations: [first, second])
        XCTAssertEqual(segments.map { $0.displayText }, ["abcd", "ef"])
        XCTAssertEqual(segments.map { $0.isCitation }, [true, false])
        assertNoLoss(message, segments)
    }

    func testDuplicateSpansRenderOnce() {
        let message = "Read John 3:16 now."
        let segments = CitationRenderer.segments(for: message, citations: [john316(), john316()])
        XCTAssertEqual(segments.map { $0.displayText }, ["Read ", "John 3:16", " now."])
    }

    func testSpanCoveringWholeMessage() {
        let message = "John 3:16"
        let segments = CitationRenderer.segments(for: message, citations: [john316()])
        guard segments.count == 1 else { return XCTFail("expected 1 segments, got \(segments.count)") }
        XCTAssertTrue(segments[0].isCitation)
    }

    // MARK: Spans nested inside longer citations

    func testShorterReferenceInsideLongerOneDoesNotConsumeOccurrence() {
        // The server counts occurrence among the (non-overlapping) spans it returns, so a
        // literal match inside a longer citation must not count toward a shorter span.
        let scenarios: [(message: String, spans: [(String, String)], expected: [String], kinds: [Bool])] = [
            ("Read John 3:16 and then John 3:1.",
             [("John 3:16", "John"), ("John 3:1", "John")],
             ["Read ", "John 3:16", " and then ", "John 3:1", "."], [false, true, false, true, false]),
            ("See 1 John 3:16 and John 3:16.",
             [("1 John 3:16", "1 John"), ("John 3:16", "John")],
             ["See ", "1 John 3:16", " and ", "John 3:16", "."], [false, true, false, true, false]),
            ("Psalm 23:1-6 and Psalm 23:1.",
             [("Psalm 23:1-6", "Psalms"), ("Psalm 23:1", "Psalms")],
             ["Psalm 23:1-6", " and ", "Psalm 23:1", "."], [true, false, true, false]),
            ("约翰福音3：16和约翰福音3：1也好。",
             [("约翰福音3：16", "John"), ("约翰福音3：1", "John")],
             ["约翰福音3：16", "和", "约翰福音3：1", "也好。"], [true, false, true, false]),
        ]
        for scenario in scenarios {
            let spans = scenario.spans.map { CitationSpan(text: $0.0, occurrence: 0, book: $0.1, chapter: 1, verse: 1) }
            for ordering in [spans, Array(spans.reversed())] {
                let segments = CitationRenderer.segments(for: scenario.message, citations: ordering)
                XCTAssertEqual(segments.map { $0.displayText }, scenario.expected, scenario.message)
                XCTAssertEqual(segments.map { $0.isCitation }, scenario.kinds, scenario.message)
                assertNoLoss(scenario.message, segments)
            }
        }
    }

    func testServerShapedOccurrenceSequencesResolveInAnyOrder() {
        let first = CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16)
        let second = CitationSpan(text: "John 3:16", occurrence: 1, book: "John", chapter: 3, verse: 16)

        let repeated = "John 3:16 first and again John 3:16 last"
        for ordering in [[first, second], [second, first]] {
            let segments = CitationRenderer.segments(for: repeated, citations: ordering)
            XCTAssertEqual(segments.map { $0.displayText }, ["John 3:16", " first and again ", "John 3:16", " last"])
            XCTAssertEqual(segments.map { $0.isCitation }, [true, false, true, false])
        }

        let mixed = "John 3:16 and John 3:16 and 1 John 3:16"
        let long = CitationSpan(text: "1 John 3:16", occurrence: 0, book: "1 John", chapter: 3, verse: 16)
        for ordering in [[first, second, long], [long, second, first], [second, long, first]] {
            let segments = CitationRenderer.segments(for: mixed, citations: ordering)
            XCTAssertEqual(
                segments.map { $0.displayText },
                ["John 3:16", " and ", "John 3:16", " and ", "1 John 3:16"]
            )
            XCTAssertEqual(segments.map { $0.isCitation }, [true, false, true, false, true])
            assertNoLoss(mixed, segments)
        }
    }

    // MARK: Wire decoding of spans

    func testSpansDecodeFromServerJson() throws {
        let json = #"[{"text":"Romans 8:28-30","start":5,"end":19,"occurrence":0,"book":"romans","chapter":8,"verse":28,"verse_end":30}]"#
        let spans = try JSONDecoder().decode([CitationSpan].self, from: Data(json.utf8))
        XCTAssertEqual(spans.count, 1)
        XCTAssertEqual(spans[0].verseEnd, 30)
        XCTAssertEqual(spans[0].start, 5)

        let message = "Read Romans 8:28-30 today."
        let segments = CitationRenderer.segments(for: message, citations: spans)
        XCTAssertEqual(segments.map { $0.displayText }, ["Read ", "Romans 8:28-30", " today."])
    }
}
