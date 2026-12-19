import XCTest
@testable import VoxQuietaCore

/// The scanner against Android's quote pairs (BITB-437), one natural quote style per language.
final class QuoteScannerTests: XCTestCase {
    /// language, message, the one quoted passage it contains (marks included)
    private let languageCases: [(String, String, String)] = [
        ("en", "\u{201C}God is love,\u{201D} he said.", "\u{201C}God is love,\u{201D}"),
        ("en", "He said \"Be still\" and waited.", "\"Be still\""),
        ("it", "Gesù disse: \u{AB}Come il Padre ha amato me\u{BB} e basta.", "\u{AB}Come il Padre ha amato me\u{BB}"),
        ("de", "Er sagte: \u{201E}Der Herr ist mein Hirte\u{201C} und schwieg.", "\u{201E}Der Herr ist mein Hirte\u{201C}"),
        ("es", "Dijo: \u{AB}El Señor es mi pastor\u{BB} y calló.", "\u{AB}El Señor es mi pastor\u{BB}"),
        ("fr", "Il dit : \u{AB} L\u{2019}Éternel est mon berger \u{BB} puis se tut.", "\u{AB} L\u{2019}Éternel est mon berger \u{BB}"),
        ("pt", "Ele disse: \u{201C}O Senhor é o meu pastor\u{201D} e calou.", "\u{201C}O Senhor é o meu pastor\u{201D}"),
        ("ar", "قال: \u{AB}الرب راعي فلا يعوزني شيء\u{BB} وصمت.", "\u{AB}الرب راعي فلا يعوزني شيء\u{BB}"),
        ("ar", "قال: \"الرب راعي\" وصمت.", "\"الرب راعي\""),
        ("ru", "Он сказал: \u{AB}Господь \u{2014} Пастырь мой\u{BB} и умолк.", "\u{AB}Господь \u{2014} Пастырь мой\u{BB}"),
        ("zh", "他说：\u{300C}耶和华是我的牧者\u{300D}然后沉默\u{3002}", "\u{300C}耶和华是我的牧者\u{300D}"),
        ("zh", "经上说\u{300A}耶和华是我的牧者\u{300B}就够了\u{3002}", "\u{300A}耶和华是我的牧者\u{300B}"),
        ("zh", "他说：\u{201C}主是我的牧者\u{201D}然后沉默\u{3002}", "\u{201C}主是我的牧者\u{201D}"),
        ("hi", "उन्होंने कहा: \u{201C}प्रभु मेरा चरवाहा है\u{201D} और चुप हो गए।", "\u{201C}प्रभु मेरा चरवाहा है\u{201D}"),
        ("ko", "그가 말했다: \u{300C}여호와는 나의 목자시니\u{300D} 그리고 침묵했다.", "\u{300C}여호와는 나의 목자시니\u{300D}"),
        ("ko", "그가 말했다: \u{201C}여호와는 나의 목자\u{201D} 그리고 침묵했다.", "\u{201C}여호와는 나의 목자\u{201D}"),
    ]

    func testEveryLanguageFindsItsNaturalQuoteStyle() {
        XCTAssertEqual(Set(languageCases.map { $0.0 }).count, 11)
        for (language, message, expected) in languageCases {
            XCTAssertEqual(QuoteScanner.quotedPassages(in: message), [expected], "\(language): \(message)")
        }
    }

    func testRangesAreUTF16OffsetsOfTheQuotedPassage() {
        let message = "A \u{201C}Be still\u{201D} B"
        XCTAssertEqual(QuoteScanner.quotedRanges(in: message), [2..<12])
    }

    func testRangesSurviveEmojiBeforeTheQuote() {
        // The emoji takes two UTF-16 units; the offsets count units, like Android.
        let message = "\u{1F333} \u{00AB}Be still\u{00BB}"
        XCTAssertEqual(QuoteScanner.quotedRanges(in: message), [3..<13])
        XCTAssertEqual(QuoteScanner.quotedPassages(in: message), ["\u{00AB}Be still\u{00BB}"])
    }

    func testStraightQuotesPairUpInOrder() {
        let message = "\"first one\" and \"second one\""
        XCTAssertEqual(QuoteScanner.quotedPassages(in: message), ["\"first one\"", "\"second one\""])
    }

    func testGermanCurlyPairOpensWithLowNineAndClosesWithLeftCurly() {
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "\u{201E}Fürchte dich nicht\u{201C}"), ["\u{201E}Fürchte dich nicht\u{201C}"])
    }

    func testRightCurlyOpensLikeAndroid() {
        // Android lists the right curly double quote among the opening marks (German style).
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "x \u{201D}Fürchte dich\u{201D} y"), ["\u{201D}Fürchte dich\u{201D}"])
    }

    func testMinimumContentIsThreeCharacters() {
        XCTAssertEqual(QuoteScanner.minimumContentLength, 3)
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\"ab\"").isEmpty)
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\"\"").isEmpty)
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "\"abc\""), ["\"abc\""])
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "\u{300C}\u{795E}\u{662F}\u{7231}\u{300D}"), ["\u{300C}\u{795E}\u{662F}\u{7231}\u{300D}"])
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\u{300C}\u{795E}\u{7231}\u{300D}").isEmpty)
    }

    func testMinimumCountsCodePointsSoAnEmojiIsOneCharacter() {
        // Two emoji are four UTF-16 units but two code points: too short, like Android.
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\"\u{1F333}\u{1F333}\"").isEmpty)
        // Three emoji are three code points (six units): long enough.
        let three = "\"\u{1F333}\u{1F333}\u{1F333}\""
        XCTAssertEqual(QuoteScanner.quotedPassages(in: three), [three])
        XCTAssertEqual(QuoteScanner.quotedRanges(in: three), [0..<8])
    }

    func testTooShortFirstPairDoesNotHideALaterQuote() {
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "\"\"abc\""), ["\"abc\""])
    }

    func testUnclosedQuoteMatchesNothing() {
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "He said \u{201C}Be still and never closed it").isEmpty)
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\u{00AB}Unclosed guillemet").isEmpty)
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "").isEmpty)
    }

    func testAQuoteNeverCrossesALineBreak() {
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\u{201C}first line\nsecond line\u{201D}").isEmpty)
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "\u{201C}first line\r\nsecond line\u{201D}").isEmpty)
        // The line break ends the failed attempt; a complete quote on the next line still matches.
        XCTAssertEqual(QuoteScanner.quotedPassages(in: "\u{00AB}open\n\u{00AB}closed\u{00BB}"), ["\u{00AB}closed\u{00BB}"])
    }

    func testNestedMarksEndAtTheFirstClosingMark() {
        // Content cannot hold a closing mark, so an inner pair ends the outer quote early.
        XCTAssertEqual(
            QuoteScanner.quotedPassages(in: "\u{201C}outer \u{2018}inner\u{2019} text\u{201D}"),
            ["\u{201C}outer \u{2018}inner\u{2019} text\u{201D}"]
        )
        XCTAssertEqual(
            QuoteScanner.quotedPassages(in: "\u{00AB}outer \u{00AB}inner\u{00BB} text\u{00BB}"),
            ["\u{00AB}outer \u{00AB}inner\u{00BB}"]
        )
    }

    func testFullwidthPunctuationInsideAQuoteIsKept() {
        let message = "他说：\u{300C}要安静，要知道我是神！\u{300D}"
        XCTAssertEqual(QuoteScanner.quotedPassages(in: message), ["\u{300C}要安静，要知道我是神！\u{300D}"])
    }

    func testSingleCurlyAndAsciiApostrophesAreNotQuoteMarks() {
        XCTAssertTrue(QuoteScanner.quotedRanges(in: "it's a \u{2018}single\u{2019} quote, don't mark").isEmpty)
    }

    func testRightToLeftTextKeepsLogicalOrderOffsets() {
        let message = "قال: \u{00AB}الرب راعي\u{00BB}"
        let ranges = QuoteScanner.quotedRanges(in: message)
        XCTAssertEqual(ranges.count, 1)
        let units = Array(message.utf16)
        XCTAssertEqual(units[ranges[0].lowerBound], 0x00AB)
        XCTAssertEqual(units[ranges[0].upperBound - 1], 0x00BB)
        XCTAssertEqual(ranges[0].upperBound, units.count)
    }

    func testTwoQuotesInOneMessageAreBothFound() {
        let message = "\u{201C}Ask and it will be given\u{201D} and \u{201C}seek and you will find\u{201D}."
        XCTAssertEqual(QuoteScanner.quotedPassages(in: message).count, 2)
    }
}
