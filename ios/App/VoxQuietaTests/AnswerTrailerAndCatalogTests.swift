import XCTest
import VoxQuietaCore
@testable import VoxQuieta

final class AnswerTrailerTests: XCTestCase {
    func testCompleteFollowUpsAndVersesCommentsAreRemoved() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- FOLLOWUPS: a|b -->"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace.\n<!--verses:John 3:16-->\n"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- followups : a -->"), "Peace.")
    }

    func testUnterminatedCommentIsRemovedToTheEnd() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- FOLLOWUPS: a|b and then more"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- VERS"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- verses: Jean 3:1"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!--"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- FOLLOWUPS: a|b"), "Peace.")
    }

    func testUnterminatedCommentThatCannotBeATrailerIsKept() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- anything at all"), "Peace. <!-- anything at all")
        XCTAssertEqual(AnswerTrailer.strip("Use <!-- like this --> in HTML"), "Use <!-- like this --> in HTML")
        XCTAssertEqual(AnswerTrailer.strip("A <!-- versesfoo"), "A <!-- versesfoo")
    }

    func testDanglingOpenerIsKeptWhenNotStreaming() {
        XCTAssertEqual(AnswerTrailer.strip("a <", trimDanglingOpener: false), "a <")
        XCTAssertEqual(MessageText.displayText("a <"), "a <")
        XCTAssertEqual(MessageText.displayText("a <", isStreaming: true), "a")
    }

    func testDanglingOpenerFragmentsAreRemoved() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <"), "Peace.")
    }

    func testOtherCommentsAndPlainTextAreKept() {
        XCTAssertEqual(AnswerTrailer.strip("Keep <!-- note --> this"), "Keep <!-- note --> this")
        XCTAssertEqual(AnswerTrailer.strip("Just text  \n"), "Just text")
        XCTAssertEqual(AnswerTrailer.strip(""), "")
    }

    func testTrailerInTheMiddleIsRemovedAndTextAfterItIsKept() {
        XCTAssertEqual(AnswerTrailer.strip("A <!-- VERSES: x --> B"), "A  B")
    }

    func testTwoTrailersAreBothRemoved() {
        XCTAssertEqual(AnswerTrailer.strip("A <!-- VERSES: x --> <!-- FOLLOWUPS: y -->"), "A")
    }
}

/// Keeps Localizable.xcstrings in step with Strings.swift (the generator and its Linux tests are in scripts/generate_ios_strings.py).
final class LocalizationCatalogTests: XCTestCase {
    private var appRoot: URL {
        return URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
    }

    private func codeKeys() throws -> Set<String> {
        let source = try String(
            contentsOf: appRoot.appendingPathComponent("VoxQuieta/Presentation/Support/Strings.swift"),
            encoding: .utf8
        )
        let marker = "localized: \""
        let keys = source.components(separatedBy: marker).dropFirst().compactMap { piece in
            return piece.components(separatedBy: "\"").first
        }
        return Set(keys)
    }

    private func catalog() throws -> [String: Any] {
        let data = try Data(contentsOf: appRoot.appendingPathComponent("VoxQuieta/Resources/Localizable.xcstrings"))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        return try XCTUnwrap(json["strings"] as? [String: Any])
    }

    private func englishValue(_ key: String, in strings: [String: Any]) -> String? {
        let entry = strings[key] as? [String: Any]
        let localizations = entry?["localizations"] as? [String: Any]
        let english = localizations?["en"] as? [String: Any]
        let unit = english?["stringUnit"] as? [String: Any]
        return unit?["value"] as? String
    }

    func testEveryKeyInStringsSwiftIsInTheCatalogAndNothingElse() throws {
        let keys = try codeKeys()
        let strings = try catalog()
        XCTAssertGreaterThanOrEqual(keys.count, 75)
        XCTAssertEqual(keys, Set(strings.keys))
        for key in keys {
            XCTAssertFalse((englishValue(key, in: strings) ?? "").isEmpty, key)
        }
    }

    func testInterpolatedStringsCarryTheirPlaceholdersInTheCatalog() throws {
        let strings = try catalog()
        XCTAssertTrue(englishValue("chat.sessionLimit", in: strings)?.contains("%lld") ?? false)
    }

    func testInterpolatedStringsResolveWithoutLeakingPlaceholders() {
        let limit = L10n.sessionLimit(7)
        XCTAssertTrue(limit.contains("7"))
        XCTAssertFalse(limit.contains("%"))
    }
}

/// BITB-446: the trailer is hidden at display time, the stored text stays raw.
final class AnswerTrailerDisplayTests: XCTestCase {
    func testOwnerExampleTrailerIsHidden() {
        let raw = "Courage comes from God.\n\n<!-- VERSES: Éphésiens 3:13; 2 Timothée 3:11; Ésaïe 41:10 -->"
        XCTAssertEqual(MessageText.displayText(raw), "Courage comes from God.")
        let rendered = MessageText.render(content: raw, citations: [])
        XCTAssertEqual(String(rendered.attributed.characters), "Courage comes from God.")
    }

    func testFollowUpsAndSpacingAndCaseVariants() {
        XCTAssertEqual(MessageText.displayText("Peace.\n<!-- FOLLOWUPS: a|b|c -->"), "Peace.")
        XCTAssertEqual(MessageText.displayText("Peace. <!--verses:John 3:16-->"), "Peace.")
        XCTAssertEqual(MessageText.displayText("Peace. <!--  Verses : John 3:16  -->\n\n"), "Peace.")
        XCTAssertEqual(MessageText.displayText("Peace.\n<!-- VERSES: x -->\n<!-- FOLLOWUPS: y -->"), "Peace.")
    }

    func testHalfReceivedTrailerWhileStreamingIsHidden() {
        XCTAssertEqual(MessageText.displayText("Peace.\n\n<!-- VERS"), "Peace.")
        XCTAssertEqual(MessageText.displayText("Peace.\n\n<!-- VERSES: Jean 3:1"), "Peace.")
        XCTAssertEqual(MessageText.displayText("Peace.\n\n<!", isStreaming: true), "Peace.")
    }

    func testNoTrailerIsUnchangedAndOrdinaryCommentIsKept() {
        XCTAssertEqual(MessageText.displayText("Plain answer."), "Plain answer.")
        XCTAssertEqual(MessageText.displayText("Keep <!-- note --> this"), "Keep <!-- note --> this")
    }

    func testCitationBeforeTheTrailerStillLinks() {
        let message = "See John 3:16 for love.\n<!-- VERSES: John 3:16; Psalm 23:1 -->"
        let spans = [
            CitationSpan(text: "John 3:16", start: 4, end: 13, occurrence: 0, book: "John", chapter: 3, verse: 16),
            // Only occurs inside the stripped trailer: must not match or crash.
            CitationSpan(text: "Psalm 23:1", start: 45, end: 55, occurrence: 0, book: "Psalm", chapter: 23, verse: 1)
        ]
        let rendered = MessageText.render(content: message, citations: spans)
        XCTAssertEqual(String(rendered.attributed.characters), "See John 3:16 for love.")
        XCTAssertEqual(rendered.targets.count, 1)
        XCTAssertEqual(rendered.targets.values.first?.book, "John")
    }

    func testCitationShiftedByAMidMessageTrailerStillLinks() {
        let message = "Peace. <!-- VERSES: Psalm 23:1 --> See John 3:16 now."
        let start = "Peace. <!-- VERSES: Psalm 23:1 --> See ".utf16.count
        let span = CitationSpan(text: "John 3:16", start: start, end: start + 9, occurrence: 0, book: "John", chapter: 3, verse: 16)
        let rendered = MessageText.render(content: message, citations: [span])
        XCTAssertEqual(String(rendered.attributed.characters), "Peace.  See John 3:16 now.")
        XCTAssertEqual(rendered.targets.count, 1)
        XCTAssertEqual(rendered.targets.values.first?.title, "John 3:16")
    }

    func testTrailerIsHiddenInEveryLanguage() {
        let samples: [(String, String)] = [
            ("en", "Ephesians 3:13; 2 Timothy 3:11; Isaiah 41:10"),
            ("it", "Efesini 3:13; 2 Timoteo 3:11; Isaia 41:10"),
            ("de", "Epheser 3,13; 2. Timotheus 3,11; Jesaja 41,10"),
            ("es", "Efesios 3:13; 2 Timoteo 3:11; Isaías 41:10"),
            ("fr", "Éphésiens 3:13; 2 Timothée 3:11; Ésaïe 41:10"),
            ("pt", "Efésios 3:13; 2 Timóteo 3:11; Isaías 41:10"),
            ("ar", "أفسس 3:13; 2 تيموثاوس 3:11; إشعياء 41:10"),
            ("ru", "Ефесянам 3:13; 2 Тимофею 3:11; Исаия 41:10"),
            ("zh", "以弗所书 3:13；提摩太后书 3:11；以赛亚书 41:10"),
            ("hi", "इफिसियों 3:13; 2 तीमुथियुस 3:11; यशायाह 41:10"),
            ("ko", "에베소서 3:13; 디모데후서 3:11; 이사야 41:10")
        ]
        XCTAssertEqual(samples.count, 11)
        for (code, books) in samples {
            let body = "Answer in \(code)."
            XCTAssertEqual(MessageText.displayText("\(body)\n\n<!-- VERSES: \(books) -->"), body, code)
            XCTAssertEqual(MessageText.displayText("\(body) <!-- FOLLOWUPS: \(books) -->"), body, code)
        }
    }
}
