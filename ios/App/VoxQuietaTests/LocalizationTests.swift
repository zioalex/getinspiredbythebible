import XCTest
@testable import VoxQuieta

/// Runtime language switching (BITB-429 slice P1). The string catalog itself is checked on Linux by
/// `scripts/test_generate_ios_strings.py`; these tests prove the compiled catalog reaches the app.
final class LocalizationTests: XCTestCase {
    private var appBundle: Bundle { return Bundle(for: AppPreferences.self) }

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

    private func catalogKeys() throws -> [String] {
        let data = try Data(contentsOf: appRoot.appendingPathComponent("VoxQuieta/Resources/Localizable.xcstrings"))
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let strings = try XCTUnwrap(json["strings"] as? [String: Any])
        return strings.keys.sorted()
    }

    func testEveryKeyResolvesInEveryLanguageFromTheAppBundle() throws {
        let keys = try catalogKeys()
        XCTAssertGreaterThanOrEqual(keys.count, 75)
        for code in LanguageSupport.supportedCodes {
            // Without the compiled <code>.lproj the lookup silently falls back to English, so
            // prove every language folder really exists in the app bundle.
            XCTAssertNotNil(
                appBundle.path(forResource: code, ofType: "lproj"),
                "\(code).lproj is missing from the app bundle"
            )
            let bundle = LocalizedBundle(root: appBundle, languageCode: code)
            XCTAssertEqual(bundle.languageCode, code)
            for key in keys {
                let marker = "MISSING-\(key)-\(code)"
                let text = bundle.string(forKey: key, defaultValue: marker)
                XCTAssertNotEqual(text, marker, "\(key) [\(code)] is not in the compiled catalog")
                XCTAssertFalse(text.isEmpty, "\(key) [\(code)]")
            }
        }
    }

    func testBundleReturnsTheArabicAndChineseStrings() {
        let arabic = LocalizedBundle(root: appBundle, languageCode: "ar")
        let chinese = LocalizedBundle(root: appBundle, languageCode: "zh")
        let english = LocalizedBundle(root: appBundle, languageCode: "en")
        XCTAssertEqual(english.string(forKey: "chat.send", defaultValue: "?"), "Send")
        XCTAssertEqual(arabic.string(forKey: "chat.send", defaultValue: "?"), "إرسال")
        XCTAssertEqual(chinese.string(forKey: "chat.send", defaultValue: "?"), "发送")
    }

    /// BITB-471: the two limit-screen buttons are translated in every language.
    func testTheSessionLimitButtonsAreTranslatedInEveryLanguage() {
        let english = LocalizedBundle(root: appBundle, languageCode: "en")
        for key in ["chat.break.continue", "chat.break.newSession"] {
            let source = english.string(forKey: key, defaultValue: "?")
            XCTAssertNotEqual(source, "?", key)
            for code in LanguageSupport.supportedCodes where code != "en" {
                let text = LocalizedBundle(root: appBundle, languageCode: code).string(forKey: key, defaultValue: "?")
                XCTAssertNotEqual(text, "?", "\(key) [\(code)]")
                XCTAssertNotEqual(text, source, "\(key) [\(code)]")
            }
        }
    }

    func testUnknownLanguageFallsBackToEnglish() {
        let bundle = LocalizedBundle(root: appBundle, languageCode: "xx")
        XCTAssertEqual(bundle.languageCode, "en")
        XCTAssertEqual(bundle.string(forKey: "chat.send", defaultValue: "?"), "Send")
    }

    func testUnknownKeyFallsBackToTheDefaultValue() {
        let bundle = LocalizedBundle(root: appBundle, languageCode: "de")
        XCTAssertEqual(bundle.string(forKey: "no.such.key", defaultValue: "Fallback"), "Fallback")
    }

    func testSettingTheLanguageChangesWhatL10nReturns() {
        let preferences = AppPreferences(defaults: TestSupport.makeDefaults(), languageCode: "en")
        XCTAssertEqual(L10n.send, "Send")
        preferences.setLanguageCode("ar")
        XCTAssertEqual(L10n.send, "إرسال")
        XCTAssertEqual(preferences.languageCode, "ar")
        XCTAssertFalse(preferences.usesDeviceLanguage)
        preferences.setLanguageCode("zh-Hans")
        XCTAssertEqual(L10n.send, "发送")
        preferences.setLanguageCode("xx")
        XCTAssertEqual(L10n.send, "发送", "an unsupported code is ignored")
    }

    func testFormattedStringsKeepTheirNumberInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let text = L10n.sessionLimit(7)
            XCTAssertTrue(text.contains("7"), code)
            XCTAssertFalse(text.contains("%"), code)
        }
    }

    func testUseDeviceLanguageClearsTheExplicitChoice() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults, languageCode: "en")
        preferences.setLanguageCode("ko")
        XCTAssertNotNil(defaults.string(forKey: AppPreferences.Keys.language))
        preferences.useDeviceLanguage()
        XCTAssertTrue(preferences.usesDeviceLanguage)
        XCTAssertNil(defaults.string(forKey: AppPreferences.Keys.language))
        XCTAssertEqual(preferences.languageCode, LanguageSupport.deviceLanguageCode())
    }

    func testOnlyArabicIsRightToLeft() {
        for code in LanguageSupport.supportedCodes {
            XCTAssertEqual(LanguageSupport.isRightToLeft(code), code == "ar", code)
        }
    }

    func testEveryLanguageHasANativeName() {
        XCTAssertEqual(LanguageSupport.nativeNames.count, 11)
        XCTAssertEqual(LanguageSupport.nativeName(for: "en"), "English")
        XCTAssertEqual(LanguageSupport.nativeName(for: "ar"), "العربية")
        for code in LanguageSupport.supportedCodes {
            XCTAssertNotEqual(LanguageSupport.nativeName(for: code), code)
        }
    }

    // MARK: iPad layout strings (BITB-428)

    func testTheIPadLayoutStringsResolveInEveryLanguage() {
        let english: [String] = {
            LocalizedBundle.shared.select("en")
            return ipadStrings()
        }()
        XCTAssertEqual(english.count, 8)
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let strings = ipadStrings()
            for (index, text) in strings.enumerated() {
                XCTAssertFalse(text.isEmpty, "\(code) #\(index)")
                if ["ar", "zh", "ko"].contains(code) {
                    XCTAssertNotEqual(text, english[index], "\(code) #\(index) is still English")
                }
            }
        }
    }

    private func ipadStrings() -> [String] {
        return [
            L10n.chatPane, L10n.readerPane, L10n.readerEmptyTitle, L10n.readerEmptyBody,
            L10n.readerPreviousChapter, L10n.readerNextChapter, L10n.sidebarShow, L10n.sidebarHide,
        ]
    }

    func testPaneOrderIsLogicalAndIndependentOfTheLayoutDirection() {
        // The panes are listed leading to trailing; a right-to-left layout mirrors them in the view
        // (so the sidebar and the reader swap sides in Arabic) while VoiceOver keeps this order.
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            XCTAssertEqual(AdaptiveLayout.panes(for: .wide, sidebarVisible: true), [.sidebar, .chat, .reader], code)
        }
    }
}
