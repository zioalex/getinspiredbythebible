import XCTest
@testable import VoxQuieta

final class PreferencesTests: XCTestCase {
    func testDefaults() {
        let preferences = AppPreferences(defaults: TestSupport.makeDefaults())
        XCTAssertEqual(preferences.theme, .system)
        XCTAssertEqual(preferences.preferredTranslation, "")
        XCTAssertEqual(preferences.interactionCount, 0)
        XCTAssertEqual(preferences.sessionMaxRequests, 10)
        XCTAssertEqual(preferences.languageCode, "en")
    }

    func testThemeAndTranslationPersistAcrossInstances() {
        let defaults = TestSupport.makeDefaults()
        let first = AppPreferences(defaults: defaults)
        first.setTheme(.dark)
        first.setPreferredTranslation("kjv")

        let second = AppPreferences(defaults: defaults)
        XCTAssertEqual(second.theme, .dark)
        XCTAssertEqual(second.preferredTranslation, "kjv")
    }

    func testClearingTheTranslationRestoresTheServerDefault() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults)
        preferences.setPreferredTranslation("web")
        preferences.setPreferredTranslation("  ")
        XCTAssertEqual(preferences.preferredTranslation, "")
        XCTAssertEqual(AppPreferences(defaults: defaults).preferredTranslation, "")
    }

    func testTranslationIsScopedPerLanguage() {
        let defaults = TestSupport.makeDefaults()
        let english = AppPreferences(defaults: defaults, languageCode: "en")
        english.setPreferredTranslation("kjv")
        XCTAssertEqual(AppPreferences(defaults: defaults, languageCode: "it").preferredTranslation, "")
        XCTAssertEqual(AppPreferences(defaults: defaults, languageCode: "en").preferredTranslation, "kjv")
    }

    func testUnknownStoredThemeFallsBackToSystem() {
        let defaults = TestSupport.makeDefaults()
        defaults.set("sepia", forKey: AppPreferences.Keys.theme)
        XCTAssertEqual(AppPreferences(defaults: defaults).theme, .system)
    }

    func testSessionIdIsStableAndPersisted() {
        let defaults = TestSupport.makeDefaults()
        let first = AppPreferences(defaults: defaults)
        let id = first.currentSessionId()
        XCTAssertFalse(id.isEmpty)
        XCTAssertEqual(first.currentSessionId(), id)
        XCTAssertEqual(AppPreferences(defaults: defaults).currentSessionId(), id)
    }

    func testInteractionCountPersistsAndNeverGoesNegative() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults)
        preferences.setInteractionCount(4)
        XCTAssertEqual(AppPreferences(defaults: defaults).interactionCount, 4)
        preferences.setInteractionCount(-3)
        XCTAssertEqual(preferences.interactionCount, 0)
    }

    func testResetSessionIssuesANewIdAndZeroesTheCount() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults)
        let old = preferences.currentSessionId()
        preferences.setInteractionCount(9)

        let fresh = preferences.resetSession()

        XCTAssertNotEqual(fresh, old)
        XCTAssertEqual(preferences.currentSessionId(), fresh)
        XCTAssertEqual(preferences.interactionCount, 0)
        XCTAssertEqual(AppPreferences(defaults: defaults).interactionCount, 0)
    }
}
