import XCTest
@testable import VoxQuieta

final class AnswerTrailerTests: XCTestCase {
    func testCompleteFollowUpsAndVersesCommentsAreRemoved() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- FOLLOWUPS: a|b -->"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace.\n<!--verses:John 3:16-->\n"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- followups : a -->"), "Peace.")
    }

    func testUnterminatedCommentIsRemovedToTheEnd() {
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- FOLLOWUPS: a|b and then more"), "Peace.")
        XCTAssertEqual(AnswerTrailer.strip("Peace. <!-- anything at all"), "Peace.")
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
        XCTAssertGreaterThan(keys.count, 40)
        XCTAssertEqual(keys, Set(strings.keys))
        for key in keys {
            XCTAssertFalse((englishValue(key, in: strings) ?? "").isEmpty, key)
        }
    }

    func testInterpolatedStringsCarryTheirPlaceholdersInTheCatalog() throws {
        let strings = try catalog()
        XCTAssertTrue(englishValue("chat.sessionLimit", in: strings)?.contains("%lld") ?? false)
        XCTAssertTrue(englishValue("config.error.missing", in: strings)?.contains("%@") ?? false)
    }

    func testInterpolatedStringsResolveWithoutLeakingPlaceholders() {
        let limit = L10n.sessionLimit(7)
        XCTAssertTrue(limit.contains("7"))
        XCTAssertFalse(limit.contains("%"))
        let missing = L10n.configErrorMissing("API_BASE_URL")
        XCTAssertTrue(missing.contains("API_BASE_URL"))
        XCTAssertFalse(missing.contains("%"))
    }
}
