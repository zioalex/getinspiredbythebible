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
