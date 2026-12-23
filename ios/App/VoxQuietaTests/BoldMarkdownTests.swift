import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// `**bold**` in answers (BITB-448): markers are removed, bold is applied, citation links survive.
final class BoldMarkdownTests: XCTestCase {
    private func plain(_ rendered: MessageText.Rendered) -> String {
        return String(rendered.attributed.characters)
    }

    private func boldText(_ rendered: MessageText.Rendered) -> [String] {
        var found: [String] = []
        for run in rendered.attributed.runs {
            if let intent = run.inlinePresentationIntent, intent.contains(.stronglyEmphasized) {
                found.append(String(rendered.attributed[run.range].characters))
            }
        }
        return found
    }

    private func linkTexts(_ rendered: MessageText.Rendered) -> [String] {
        var found: [String] = []
        for run in rendered.attributed.runs where run.link != nil {
            found.append(String(rendered.attributed[run.range].characters))
        }
        return found
    }

    private func span(_ text: String, occurrence: Int = 0) -> CitationSpan {
        return CitationSpan(text: text, occurrence: occurrence, book: "Luke", chapter: 1, verse: 1)
    }

    func testPlainBoldLosesMarkersAndIsBold() {
        let rendered = MessageText.render(content: "Be **still** now", citations: [])
        XCTAssertEqual(plain(rendered), "Be still now")
        XCTAssertEqual(boldText(rendered), ["still"])
    }

    func testBoldAroundACitationKeepsTheLinkAndBoldsIt() {
        let rendered = MessageText.render(content: "See **Luke 1:1** today", citations: [span("Luke 1:1")])
        XCTAssertEqual(plain(rendered), "See Luke 1:1 today")
        XCTAssertEqual(linkTexts(rendered), ["Luke 1:1"])
        XCTAssertEqual(boldText(rendered), ["Luke 1:1"])
        XCTAssertEqual(rendered.targets.count, 1)
        XCTAssertEqual(rendered.targets.values.first?.book, "Luke")
    }

    func testBoldSpanWithSpacesKeepsTheSpaces() {
        let rendered = MessageText.render(content: "See ** luca 1:1 ** now", citations: [span("luca 1:1")])
        XCTAssertFalse(plain(rendered).contains("*"))
        XCTAssertEqual(plain(rendered), "See  luca 1:1  now")
        XCTAssertEqual(linkTexts(rendered), ["luca 1:1"])
        XCTAssertEqual(boldText(rendered).joined(), " luca 1:1 ")
    }

    func testRepeatedBoldCitationsMatchByOccurrenceOnTheOriginalText() {
        let message = "**John 3:16** and again **John 3:16**."
        let rendered = MessageText.render(content: message, citations: [span("John 3:16", occurrence: 0), span("John 3:16", occurrence: 1)])
        XCTAssertEqual(plain(rendered), "John 3:16 and again John 3:16.")
        XCTAssertEqual(linkTexts(rendered), ["John 3:16", "John 3:16"])
        XCTAssertEqual(rendered.targets.count, 2)
    }

    func testOffsetsLinkTheCopyAfterACodeSpanCopy() {
        let message = "Use `John 3:16` or John 3:16."
        let cite = CitationSpan(text: "John 3:16", start: 19, end: 28, occurrence: 0, book: "John", chapter: 3, verse: 16)
        let rendered = MessageText.render(content: message, citations: [cite])
        var linkStarts: [Int] = []
        for run in rendered.attributed.runs where run.link != nil {
            linkStarts.append(String(rendered.attributed[..<run.range.lowerBound].characters).utf16.count)
        }
        XCTAssertEqual(linkStarts, [19])
        XCTAssertEqual(linkTexts(rendered), ["John 3:16"])
    }

    func testBoldAcrossAQuoteKeepsTheQuoteLook() {
        let rendered = MessageText.render(content: "He said **\u{201C}Be still\u{201D} always** ok", citations: [])
        XCTAssertEqual(plain(rendered), "He said \u{201C}Be still\u{201D} always ok")
        XCTAssertEqual(rendered.quotedPassages, ["\u{201C}Be still\u{201D}"])
        XCTAssertEqual(boldText(rendered).joined(), "\u{201C}Be still\u{201D} always")
    }

    func testUnpairedMarkersStayAsWritten() {
        let rendered = MessageText.render(content: "A **b and c", citations: [])
        XCTAssertEqual(plain(rendered), "A **b and c")
        XCTAssertTrue(boldText(rendered).isEmpty)
    }

    func testBulletsAreLeftAlone() {
        let message = "* one\n* two\n- three"
        let rendered = MessageText.render(content: message, citations: [])
        XCTAssertEqual(plain(rendered), message)
        XCTAssertTrue(boldText(rendered).isEmpty)
    }

    func testMarkersInsideAWordAndEmptyPairs() {
        XCTAssertEqual(plain(MessageText.render(content: "a**b**c", citations: [])), "abc")
        XCTAssertEqual(plain(MessageText.render(content: "x **** y", citations: [])), "x **** y")
    }

    func testScriptsInsideBold() {
        for sample in ["这是**重点**文字", "قال **الله** كلمة", "यह **महत्वपूर्ण** है"] {
            let rendered = MessageText.render(content: sample, citations: [])
            XCTAssertFalse(plain(rendered).contains("*"), sample)
            XCTAssertEqual(boldText(rendered).count, 1, sample)
        }
    }

    private let citationSamples: [(String, String)] = [
        ("en", "John 3:16"), ("it", "Giovanni 3:16"), ("de", "Römer 13,1-2"), ("es", "Juan 3:16"),
        ("fr", "Jean 3,16"), ("pt", "João 3:16"), ("ar", "يوحنا ٣:١٦"), ("ru", "1 Коринфянам 13:4"),
        ("zh", "约翰福音10:28"), ("hi", "यूहन्ना ५:२४"), ("ko", "요한복음 3:16"),
    ]

    func testBoldCitationInAllElevenLanguages() {
        XCTAssertEqual(Set(citationSamples.map { $0.0 }).count, 11)
        for (language, cite) in citationSamples {
            let rendered = MessageText.render(content: "A **\(cite)** B", citations: [span(cite)])
            XCTAssertEqual(plain(rendered), "A \(cite) B", language)
            XCTAssertFalse(plain(rendered).contains("*"), language)
            XCTAssertEqual(linkTexts(rendered), [cite], language)
            XCTAssertEqual(boldText(rendered), [cite], language)
        }
    }

    func testVerseLinksAreBoldEvenWithoutMarkersInAllElevenLanguages() {
        for (language, cite) in citationSamples {
            let rendered = MessageText.render(content: "A \(cite) B and plain", citations: [span(cite)])
            XCTAssertEqual(linkTexts(rendered), [cite], language)
            XCTAssertEqual(boldText(rendered), [cite], language)
        }
    }

    func testCopyAndSpokenTextHaveNoMarkers() {
        XCTAssertEqual(MessageText.plainText("Read **John 3:16** now\n<!-- VERSES: John 3:16 -->"), "Read John 3:16 now")
        XCTAssertEqual(MessageText.plainText("Read **John 3:16", isStreaming: true), "Read **John 3:16")
        XCTAssertEqual(MessageText.displayText("Read **John 3:16**"), "Read **John 3:16**")
    }
}
