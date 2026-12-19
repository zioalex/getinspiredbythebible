import SwiftUI
import VoxQuietaCore
import XCTest
@testable import VoxQuieta

/// Quote colouring in the rendered message (BITB-437): the scanner finds the quotes, the renderer
/// styles them without disturbing citation links.
final class QuoteRenderingTests: XCTestCase {
    private func quotedText(in attributed: AttributedString) -> [String] {
        var found: [String] = []
        for run in attributed.runs {
            if run.swiftUI.backgroundColor != nil {
                found.append(String(attributed[run.range].characters))
            }
        }
        return found
    }

    private func linkTexts(in attributed: AttributedString) -> [String] {
        var found: [String] = []
        for run in attributed.runs {
            if run.link != nil {
                found.append(String(attributed[run.range].characters))
            }
        }
        return found
    }

    private let languageMessages: [(String, String, String)] = [
        ("en", "He said \u{201C}Be still and know\u{201D} today.", "\u{201C}Be still and know\u{201D}"),
        ("it", "Disse \u{AB}Sii forte e coraggioso\u{BB} oggi.", "\u{AB}Sii forte e coraggioso\u{BB}"),
        ("de", "Er sagte \u{201E}Fürchte dich nicht\u{201C} heute.", "\u{201E}Fürchte dich nicht\u{201C}"),
        ("es", "Dijo \u{AB}No temas porque yo estoy contigo\u{BB} hoy.", "\u{AB}No temas porque yo estoy contigo\u{BB}"),
        ("fr", "Il dit \u{AB} Ne crains rien \u{BB} aujourd\u{2019}hui.", "\u{AB} Ne crains rien \u{BB}"),
        ("pt", "Disse \u{201C}Não temas porque estou contigo\u{201D} hoje.", "\u{201C}Não temas porque estou contigo\u{201D}"),
        ("ar", "قال \u{AB}لا تخف لأني معك\u{BB} اليوم.", "\u{AB}لا تخف لأني معك\u{BB}"),
        ("ru", "Он сказал \u{AB}Не бойся, ибо Я с тобою\u{BB} сегодня.", "\u{AB}Не бойся, ибо Я с тобою\u{BB}"),
        ("zh", "他说\u{300C}不要害怕因为我与你同在\u{300D}今天。", "\u{300C}不要害怕因为我与你同在\u{300D}"),
        ("hi", "उन्होंने कहा \u{201C}मत डर क्योंकि मैं तेरे साथ हूं\u{201D} आज।", "\u{201C}मत डर क्योंकि मैं तेरे साथ हूं\u{201D}"),
        ("ko", "그가 말했다 \u{300C}두려워하지 말라 내가 너와 함께 함이라\u{300D} 오늘.", "\u{300C}두려워하지 말라 내가 너와 함께 함이라\u{300D}"),
    ]

    func testEveryLanguageStylesItsQuoteAndKeepsTheText() {
        XCTAssertEqual(languageMessages.count, 11)
        for (language, message, expected) in languageMessages {
            let rendered = MessageText.render(content: message, citations: [])
            XCTAssertEqual(rendered.quotedPassages, [expected], language)
            XCTAssertEqual(String(rendered.attributed.characters), message, language)
            XCTAssertEqual(quotedText(in: rendered.attributed), [expected], language)
        }
    }

    func testMessageWithoutQuotesHasNoQuoteStyling() {
        let rendered = MessageText.render(content: "God is near to all who call on him.", citations: [])
        XCTAssertTrue(rendered.quotedPassages.isEmpty)
        XCTAssertTrue(quotedText(in: rendered.attributed).isEmpty)
    }

    func testCitationInsideAQuoteStaysALinkAndTheQuoteStaysStyled() {
        let message = "He said \u{201C}Love one another (John 13:34) as I loved you\u{201D} to them."
        let span = CitationSpan(text: "John 13:34", occurrence: 0, book: "John", chapter: 13, verse: 34)
        let rendered = MessageText.render(content: message, citations: [span])
        XCTAssertEqual(String(rendered.attributed.characters), message)
        XCTAssertEqual(rendered.quotedPassages.count, 1)
        XCTAssertEqual(linkTexts(in: rendered.attributed), ["John 13:34"])
        XCTAssertEqual(rendered.targets.count, 1)
        // The tint covers the whole quote, link included.
        XCTAssertEqual(
            quotedText(in: rendered.attributed).joined(),
            "\u{201C}Love one another (John 13:34) as I loved you\u{201D}"
        )
    }

    func testQuoteNextToACitationKeepsBothTheLinkAndTheQuoteStyle() {
        let message = "See John 3:16 \u{201C}God so loved the world\u{201D} and more."
        let span = CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16)
        let rendered = MessageText.render(content: message, citations: [span])
        XCTAssertEqual(String(rendered.attributed.characters), message)
        XCTAssertEqual(linkTexts(in: rendered.attributed), ["John 3:16"])
        XCTAssertEqual(quotedText(in: rendered.attributed), ["\u{201C}God so loved the world\u{201D}"])
    }

    func testUnclosedAndTooShortQuotesAreNotStyled() {
        XCTAssertTrue(MessageText.render(content: "He said \u{201C}Be still", citations: []).quotedPassages.isEmpty)
        XCTAssertTrue(MessageText.render(content: "He said \"ab\" and left", citations: []).quotedPassages.isEmpty)
    }

    func testEmptyMessageRendersNothing() {
        let rendered = MessageText.render(content: "", citations: [])
        XCTAssertTrue(String(rendered.attributed.characters).isEmpty)
    }
}
