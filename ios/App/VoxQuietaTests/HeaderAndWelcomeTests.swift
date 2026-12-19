import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// The header count badge, the language picker's selection logic and the starter-chip send path
/// (BITB-437).
@MainActor
final class HeaderAndWelcomeTests: XCTestCase {
    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    // MARK: Verses badge

    func testBadgeIsHiddenAtZeroAndShowsTheCount() {
        XCTAssertNil(VersesBadge.text(for: 0))
        XCTAssertNil(VersesBadge.text(for: -3))
        XCTAssertEqual(VersesBadge.text(for: 1), "1")
        XCTAssertEqual(VersesBadge.text(for: 12), "12")
        XCTAssertEqual(VersesBadge.text(for: 99), "99")
        XCTAssertEqual(VersesBadge.text(for: 100), "99+")
    }

    func testBadgeAccessibilityLabelIncludesTheCount() {
        XCTAssertEqual(VersesBadge.accessibilityLabel(base: "Related verses", count: 0), "Related verses")
        XCTAssertEqual(VersesBadge.accessibilityLabel(base: "Related verses", count: 5), "Related verses, 5")
    }

    // MARK: Language picker

    func testLanguageSelectionFollowsTheDeviceUntilAnExplicitChoice() {
        let preferences = AppPreferences(defaults: TestSupport.makeDefaults())
        XCTAssertEqual(preferences.languageSelection, "")
        preferences.applyLanguageSelection("de")
        XCTAssertEqual(preferences.languageSelection, "de")
        XCTAssertEqual(preferences.languageCode, "de")
        XCTAssertFalse(preferences.usesDeviceLanguage)
        preferences.applyLanguageSelection("")
        XCTAssertEqual(preferences.languageSelection, "")
        XCTAssertTrue(preferences.usesDeviceLanguage)
        XCTAssertEqual(preferences.languageCode, LanguageSupport.deviceLanguageCode())
    }

    func testEveryListedLanguageCanBeSelectedAndUnsupportedOnesAreIgnored() {
        let preferences = AppPreferences(defaults: TestSupport.makeDefaults())
        for code in LanguageSupport.supportedCodes {
            preferences.applyLanguageSelection(code)
            XCTAssertEqual(preferences.languageSelection, code)
        }
        preferences.applyLanguageSelection("xx")
        XCTAssertEqual(preferences.languageSelection, LanguageSupport.supportedCodes.last)
    }

    // MARK: Starter chips

    func testStarterPromptsAreOneHundredNonEmptyDistinctStrings() {
        let prompts = L10n.starterPrompts
        XCTAssertEqual(prompts.count, 100)
        // English has 100 distinct prompts. The one known repeat (Korean 27 and 90) is pinned for
        // every language in scripts/test_generate_ios_strings.py and handled by StarterPrompts.choose.
        XCTAssertEqual(Set(prompts).count, 100)
        XCTAssertFalse(prompts.contains { $0.isEmpty })
        XCTAssertEqual(prompts.first, "I'm struggling and need God's comfort")
    }

    func testStarterPromptsFollowTheUILanguage() {
        LocalizedBundle.shared.select("de")
        let german = L10n.starterPrompts
        LocalizedBundle.shared.select("en")
        let english = L10n.starterPrompts
        XCTAssertEqual(german.count, 100)
        XCTAssertNotEqual(german, english)
    }

    func testTappingAChipSendsItsTextAndClearsTheInput() async throws {
        let api = FakeChatAPI(scripts: [.lines(TestSupport.johnLines)])
        let store = try TestSupport.makeStore()
        let preferences = TestSupport.makePreferences()
        let model = ChatViewModel(api: api, store: store, preferences: preferences, finalizeRetryDelay: 0)
        model.inputText = "half typed"

        model.sendPrompt("Help me find the strength to forgive")
        await model.currentTask?.value

        XCTAssertEqual(api.requests.first?.message, "Help me find the strength to forgive")
        XCTAssertEqual(model.messages.first?.role, .user)
        XCTAssertEqual(model.messages.first?.content, "Help me find the strength to forgive")
        XCTAssertEqual(model.inputText, "")
    }

    func testChipDoesNotOverwriteADraftThatIsAlreadyBeingSent() throws {
        let api = FakeChatAPI(scripts: [.lines(TestSupport.johnLines)])
        let model = ChatViewModel(api: api, store: try TestSupport.makeStore(), preferences: TestSupport.makePreferences(), finalizeRetryDelay: 0)
        model.inputText = "my draft"
        model.send()

        model.sendPrompt("a chip")

        XCTAssertEqual(model.inputText, "my draft")
    }

    func testChipIsIgnoredWhileTheSessionLimitIsReached() throws {
        let api = FakeChatAPI(scripts: [])
        let store = try TestSupport.makeStore()
        let preferences = TestSupport.makePreferences(max: 1)
        preferences.setInteractionCount(1)
        let model = ChatViewModel(api: api, store: store, preferences: preferences, finalizeRetryDelay: 0)
        XCTAssertTrue(model.isSessionLimitReached)

        model.sendPrompt("Anything")

        XCTAssertTrue(model.messages.isEmpty)
        XCTAssertTrue(api.requests.isEmpty)
    }
}

/// The Bible-version choices shared by Settings and the header sheet (BITB-437).
final class TranslationChoicesTests: XCTestCase {
    private func info(_ code: String, _ name: String) -> TranslationInfo {
        return TranslationInfo(code: code, name: name, language: "English", languageCode: "en")
    }

    func testAutoComesFirstThenEveryTranslation() {
        let choices = TranslationChoices.options(saved: "", translations: [info("kjv", "King James"), info("web", "World English")])
        XCTAssertEqual(choices.map { $0.code }, ["", "kjv", "web"])
        XCTAssertNil(choices[0].name)
        XCTAssertEqual(choices[2].name, "World English")
    }

    func testSavedChoiceMissingFromTheListStaysSelectable() {
        let choices = TranslationChoices.options(saved: "asv", translations: [info("kjv", "King James")])
        XCTAssertEqual(choices.map { $0.code }, ["", "asv", "kjv"])
        XCTAssertEqual(choices[1].name, "asv")
    }

    func testSavedChoiceInTheListIsNotRepeated() {
        let choices = TranslationChoices.options(saved: "kjv", translations: [info("kjv", "King James")])
        XCTAssertEqual(choices.map { $0.code }, ["", "kjv"])
    }
}

/// BITB-446: the trailing header buttons live in one toolbar item; their order is pinned here.
final class HeaderButtonsTests: XCTestCase {
    func testOrderWithRelatedVerses() {
        XCTAssertEqual(HeaderButtons.trailing(hasRelatedVerses: true),
                       [.relatedVerses, .bibleVersion, .language, .newChat])
    }

    func testRelatedVersesIsHiddenAtZero() {
        XCTAssertEqual(HeaderButtons.trailing(hasRelatedVerses: false),
                       [.bibleVersion, .language, .newChat])
    }

    func testButtonsFitASmallIPhone() {
        let titleWidth: CGFloat = 90
        let width = 44 + 4 * HeaderButtons.buttonWidth + 32 + titleWidth
        XCTAssertLessThanOrEqual(width, 375)
        XCTAssertGreaterThanOrEqual(HeaderButtons.buttonHeight, 44)
    }
}
