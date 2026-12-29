import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// What the crisis card shows, in every language (BITB-255 / BITB-429 P2). The fixed text comes
/// from `L10n`, so each test selects the language first and compares with the compiled catalog.
final class CrisisCardTests: XCTestCase {
    private var appRoot: URL {
        return URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
    }

    override func setUp() {
        super.setUp()
        LocalizedBundle.shared.select("en")
    }

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    private func catalog() throws -> [String: Any] {
        let data = try Data(contentsOf: appRoot.appendingPathComponent("VoxQuieta/Resources/Localizable.xcstrings"))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        return try XCTUnwrap(json["strings"] as? [String: Any])
    }

    private func text(_ key: String, _ code: String, in strings: [String: Any]) throws -> String {
        let entry = try XCTUnwrap(strings[key] as? [String: Any], key)
        let localizations = try XCTUnwrap(entry["localizations"] as? [String: Any], key)
        let language = try XCTUnwrap(localizations[code] as? [String: Any], "\(key) [\(code)]")
        let unit = try XCTUnwrap(language["stringUnit"] as? [String: Any], key)
        return try XCTUnwrap(unit["value"] as? String, key)
    }

    private func sample(country: String? = "US", emergency: String? = "911") -> CrisisResources {
        return CrisisResources(
            kind: "self_harm",
            country: country,
            countrySource: "locale",
            emergency: emergency.map { CrisisEmergency(number: $0) },
            lines: [
                CrisisLine(name: "Line A", phone: "(800) 273-8255", sms: "741 741", hours: "24/7", url: "https://example.test/chat"),
                CrisisLine(name: "Line B", phone: "  ", sms: nil, hours: " ", url: "not a web address"),
            ],
            internationalUrl: "https://example.test/help",
            availableCountries: ["US", "GB", "IT"]
        )
    }

    // MARK: Every language

    func testCardTextComesFromTheCatalogInAllElevenLanguages() throws {
        let strings = try catalog()
        let englishHeading = try text("crisis.heading", "en", in: strings)
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let heading = try text("crisis.heading", code, in: strings)
            let emergencyLabel = try text("crisis.emergencyLabel", code, in: strings)
            let callWord = try text("crisis.call", code, in: strings)
            let textWord = try text("crisis.text", code, in: strings)
            let international = try text("crisis.international", code, in: strings)
            let model = CrisisCardModel(resources: sample(), chosenCountry: nil, languageCode: code)

            XCTAssertEqual(model.heading, heading, code)
            XCTAssertFalse(model.heading.isEmpty, code)
            if code != "en" {
                XCTAssertNotEqual(model.heading, englishHeading, "\(code) heading is English")
            }

            let emergency = try XCTUnwrap(model.emergency, code)
            XCTAssertEqual(emergency.label, "\(emergencyLabel): 911", code)
            XCTAssertEqual(emergency.url.absoluteString, "tel:911", code)
            XCTAssertFalse(emergency.accessibilityLabel.contains("%"), code)
            XCTAssertTrue(emergency.accessibilityLabel.contains("911"), code)
            XCTAssertNil(model.fallbackHint, code)

            let first = model.lines[0]
            XCTAssertEqual(first.call?.label, "\(callWord) (800) 273-8255", code)
            XCTAssertEqual(first.call?.url.absoluteString, "tel:8002738255", code)
            XCTAssertEqual(first.text?.label, "\(textWord) 741 741", code)
            XCTAssertEqual(first.text?.url.absoluteString, "sms:741741", code)
            XCTAssertEqual(first.hours, "24/7", code)
            XCTAssertEqual(first.web?.label, "example.test/chat", code)
            XCTAssertTrue(first.call?.accessibilityLabel.contains("Line A") ?? false, code)
            XCTAssertFalse(first.call?.accessibilityLabel.contains("%") ?? true, code)

            XCTAssertEqual(model.international?.label, international, code)

            // The country in the button is named in the app language, never a raw placeholder.
            let title = try XCTUnwrap(model.countryButtonTitle, code)
            XCTAssertFalse(title.contains("%"), code)
            XCTAssertTrue(title.contains(CrisisCardModel.countryName("US", languageCode: code)), code)
        }
    }

    func testFallbackHintTextKeepsThePlaceholderValueInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let model = CrisisCardModel(resources: sample(country: nil, emergency: nil), languageCode: code)
            let hint = model.fallbackHint
            XCTAssertNil(model.emergency, code)
            XCTAssertEqual(hint?.url.absoluteString, "tel:112", code)
            XCTAssertTrue(hint?.label.contains("112") ?? false, code)
            XCTAssertFalse(hint?.label.contains("%") ?? true, code)
            XCTAssertEqual(model.countryButtonTitle, L10n.crisisChooseCountry, code)
        }
    }

    func testPendingCountryNoteNamesTheCountryInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let model = CrisisCardModel(resources: sample(country: "US"), chosenCountry: "IT", languageCode: code)
            let name = CrisisCardModel.countryName("IT", languageCode: code)
            XCTAssertTrue(model.pendingNote?.contains(name) ?? false, code)
            XCTAssertFalse(model.pendingNote?.contains("%") ?? true, code)
            XCTAssertTrue(model.countryButtonTitle?.contains(name) ?? false, code)
        }
    }

    func testRightToLeftAndCjkNamesStayReadableStrings() {
        for code in ["ar", "zh", "hi", "ko", "ru"] {
            LocalizedBundle.shared.select(code)
            let model = CrisisCardModel(resources: sample(), languageCode: code)
            XCTAssertFalse(model.heading.isEmpty, code)
            XCTAssertNotEqual(CrisisCardModel.countryName("IT", languageCode: code), "IT", "\(code) country name")
        }
    }

    // MARK: Rules

    func testEmptyPayloadStillGivesAUsableCard() {
        let model = CrisisCardModel(resources: CrisisResources(), languageCode: "en")
        XCTAssertEqual(model.heading, L10n.crisisHeading)
        XCTAssertNil(model.emergency)
        XCTAssertEqual(model.fallbackHint?.url.absoluteString, "tel:112")
        XCTAssertTrue(model.lines.isEmpty)
        XCTAssertNil(model.international, "an empty address is never shown as a link")
        XCTAssertNil(model.countryButtonTitle, "no other countries to pick")
        XCTAssertNil(model.pendingNote)
    }

    func testBlankFieldsAndUnsafeAddressesAreDropped() {
        let model = CrisisCardModel(resources: sample(), languageCode: "en")
        let second = model.lines[1]
        XCTAssertNil(second.call)
        XCTAssertNil(second.text)
        XCTAssertNil(second.hours)
        XCTAssertNil(second.web)
        let scripted = CrisisResources(lines: [CrisisLine(name: "X", url: "javascript:alert(1)")], internationalUrl: "tel:112")
        let unsafe = CrisisCardModel(resources: scripted, languageCode: "en")
        XCTAssertNil(unsafe.lines[0].web)
        XCTAssertNil(unsafe.international)
    }

    func testCountriesAreSortedByLocalizedName() {
        let model = CrisisCardModel(resources: sample(), languageCode: "en")
        XCTAssertEqual(model.countries.map { $0.code }, ["IT", "GB", "US"].sorted {
            CrisisCardModel.countryName($0, languageCode: "en").localizedStandardCompare(CrisisCardModel.countryName($1, languageCode: "en")) == .orderedAscending
        })
    }

    func testAPickEqualToTheCardCountryNeedsNoNote() {
        let model = CrisisCardModel(resources: sample(country: "US"), chosenCountry: "US", languageCode: "en")
        XCTAssertNil(model.pendingNote)
        XCTAssertEqual(model.countryButtonTitle, L10n.crisisNotInCountry(CrisisCardModel.countryName("US", languageCode: "en")))
    }

    func testUnknownCountryCodeFallsBackToTheCode() {
        XCTAssertEqual(CrisisCardModel.countryName("ZZ", languageCode: "en"), "ZZ")
    }

    func testRequestRegionPrefersThePickThenTheDevice() {
        let picked = CrisisCardModel.requestRegion(override: "IT", deviceRegion: "US")
        XCTAssertEqual(picked.region, "IT")
        XCTAssertTrue(picked.isOverride)
        let device = CrisisCardModel.requestRegion(override: nil, deviceRegion: "US")
        XCTAssertEqual(device.region, "US")
        XCTAssertFalse(device.isOverride)
        let emptyPick = CrisisCardModel.requestRegion(override: "", deviceRegion: "DE")
        XCTAssertEqual(emptyPick.region, "DE")
        XCTAssertFalse(emptyPick.isOverride)
        let none = CrisisCardModel.requestRegion(override: nil, deviceRegion: nil)
        XCTAssertNil(none.region)
        XCTAssertFalse(none.isOverride)
        XCTAssertNil(CrisisCardModel.requestRegion(override: nil, deviceRegion: "USA").region, "only two-letter codes")
    }
}

/// BITB-547 / BITB-542: the list rests on the top of a reply, with or without a crisis card.
final class ChatScrollRuleTests: XCTestCase {
    func testAReplyIsShownFromItsTop() {
        var reply = ChatMessage(id: "a", role: .assistant, content: "I am here with you.")
        XCTAssertEqual(ChatScrollRule.anchor(for: reply), .top)

        reply.crisis = CrisisResources()
        XCTAssertEqual(ChatScrollRule.anchor(for: reply), .top)

        let question = ChatMessage(id: "q", role: .user, content: "Hello")
        XCTAssertEqual(ChatScrollRule.anchor(for: question), .bottom)
    }

    /// BITB-554: a short local message rests at the end, so the list is never left blank.
    func testANoticeOrAnErrorIsShownAtTheEnd() {
        let notice = ChatMessage(id: "n", role: .assistant, content: "Time for a break.", kind: .notice)
        XCTAssertEqual(ChatScrollRule.anchor(for: notice), .bottom)

        let error = ChatMessage(id: "e", role: .assistant, content: "Something went wrong.", kind: .error)
        XCTAssertEqual(ChatScrollRule.anchor(for: error), .bottom)
    }
}

/// BITB-550: the cited verses are shown with their text under a finished answer.
final class VerseCardTests: XCTestCase {
    func testAFinishedAnswerShowsEachCitedVerseOnce() {
        let john = Verse(book: "John", chapter: 3, verse: 16, text: "For God so loved the world")
        let blank = Verse(book: "John", chapter: 3, verse: 17, text: "///")
        var message = ChatMessage(id: "a", role: .assistant, content: "See John 3:16.")
        message.resolvedVerses = [john, john, blank]
        XCTAssertEqual(message.verseCards, [john])

        message.isStreaming = true
        XCTAssertEqual(message.verseCards, [])

        message.isStreaming = false
        message.kind = .error
        XCTAssertEqual(message.verseCards, [])
    }
}
