import XCTest
@testable import VoxQuieta

final class PreferencesTests: XCTestCase {
    override func tearDown() {
        // setLanguageCode switches the shared string bundle; put it back for the other tests.
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    func testDefaults() {
        let preferences = AppPreferences(defaults: TestSupport.makeDefaults())
        XCTAssertEqual(preferences.theme, .system)
        XCTAssertEqual(preferences.preferredTranslation, "")
        XCTAssertEqual(preferences.interactionCount, 0)
        XCTAssertEqual(preferences.sessionMaxRequests, 10)
        XCTAssertEqual(preferences.languageCode, LanguageSupport.deviceLanguageCode())
    }

    // MARK: Language

    func testPreferredLanguagesMapToTheElevenSupportedCodes() {
        let tags = [
            "en-US": "en", "it-IT": "it", "de-DE": "de", "es-419": "es", "fr-CA": "fr", "pt-BR": "pt",
            "ar-SA": "ar", "ru-RU": "ru", "zh-Hans-CN": "zh", "zh-Hant-TW": "zh", "hi-IN": "hi", "ko-KR": "ko",
            "pt_PT": "pt", "DE": "de",
        ]
        for (tag, expected) in tags {
            XCTAssertEqual(LanguageSupport.code(forPreferredLanguages: [tag]), expected, tag)
        }
        XCTAssertEqual(Set(tags.values), Set(LanguageSupport.supportedCodes))
    }

    func testUnsupportedLanguagesFallBackInPreferenceOrder() {
        XCTAssertEqual(LanguageSupport.code(forPreferredLanguages: ["sv-SE", "de-AT", "fr"]), "de")
        XCTAssertEqual(LanguageSupport.code(forPreferredLanguages: ["sv-SE", "nl"]), "en")
        XCTAssertEqual(LanguageSupport.code(forPreferredLanguages: []), "en")
    }

    func testExplicitLanguageOverridesTheDeviceAndPersists() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults, languageCode: "en")
        preferences.setPreferredTranslation("kjv")
        preferences.setLanguageCode("ko-KR")
        XCTAssertEqual(preferences.languageCode, "ko")
        XCTAssertEqual(preferences.preferredTranslation, "", "translation is stored per language")

        XCTAssertEqual(AppPreferences(defaults: defaults).languageCode, "ko")
        preferences.setLanguageCode("xx")
        XCTAssertEqual(preferences.languageCode, "ko", "unsupported codes are ignored")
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
