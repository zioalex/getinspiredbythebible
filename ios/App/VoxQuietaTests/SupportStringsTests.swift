import XCTest
@testable import VoxQuieta

/// Church finder, contact form and diagnostic sheet text in all 11 languages (BITB-439): every
/// string resolves, is non-empty, is translated (not the English text), and keeps its format
/// placeholders. The Linux test `scripts/test_generate_ios_strings.py` checks the same catalog
/// against Android's wording.
@MainActor
final class SupportStringsTests: XCTestCase {
    override func setUp() {
        super.setUp()
        LocalizedBundle.shared.select("en")
    }

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    private let strings: [(name: String, text: () -> String)] = [
        ("churchBannerText", { L10n.churchBannerText }),
        ("churchFind", { L10n.churchFind }),
        ("churchDismiss", { L10n.churchDismiss }),
        ("churchClose", { L10n.churchClose }),
        ("churchSearchPlaceholder", { L10n.churchSearchPlaceholder }),
        ("churchSearchButton", { L10n.churchSearchButton }),
        ("churchSearchHint", { L10n.churchSearchHint }),
        ("churchLocationRequired", { L10n.churchLocationRequired }),
        ("churchEnterLocation", { L10n.churchEnterLocation }),
        ("churchNoneFound", { L10n.churchNoneFound }),
        ("churchNoneHint", { L10n.churchNoneHint }),
        ("churchWebsite", { L10n.churchWebsite }),
        ("churchEmail", { L10n.churchEmail }),
        ("churchEntry", { L10n.churchEntry }),
        ("supportSection", { L10n.supportSection }),
        ("contactSection", { L10n.contactSection }),
        ("contactOpen", { L10n.contactOpen }),
        ("contactSubtitle", { L10n.contactSubtitle }),
        ("contactSubjectLabel", { L10n.contactSubjectLabel }),
        ("contactSubjectSpiritual", { L10n.contactSubjectSpiritual }),
        ("contactSubjectFeedback", { L10n.contactSubjectFeedback }),
        ("contactSubjectBug", { L10n.contactSubjectBug }),
        ("contactSubjectFeature", { L10n.contactSubjectFeature }),
        ("contactSubjectOther", { L10n.contactSubjectOther }),
        ("contactEmailLabel", { L10n.contactEmailLabel }),
        ("contactEmailPlaceholder", { L10n.contactEmailPlaceholder }),
        ("contactEmailRequired", { L10n.contactEmailRequired }),
        ("contactEmailInvalid", { L10n.contactEmailInvalid }),
        ("contactMessageLabel", { L10n.contactMessageLabel }),
        ("contactMessagePlaceholder", { L10n.contactMessagePlaceholder }),
        ("contactMessageRequired", { L10n.contactMessageRequired }),
        ("contactBugStepsLabel", { L10n.contactBugStepsLabel }),
        ("contactBugStepsPlaceholder", { L10n.contactBugStepsPlaceholder }),
        ("contactBugExpectedLabel", { L10n.contactBugExpectedLabel }),
        ("contactBugExpectedPlaceholder", { L10n.contactBugExpectedPlaceholder }),
        ("contactPrivacyNote", { L10n.contactPrivacyNote }),
        ("contactSend", { L10n.contactSend }),
        ("contactSuccessTitle", { L10n.contactSuccessTitle }),
        ("contactSuccessDescription", { L10n.contactSuccessDescription }),
        ("errorContactEmailInvalid", { L10n.errorContactEmailInvalid }),
        ("diagnosticNote", { L10n.diagnosticNote }),
        ("diagnosticOpen", { L10n.diagnosticOpen }),
        ("diagnosticDoingLabel", { L10n.diagnosticDoingLabel }),
        ("diagnosticDoingPlaceholder", { L10n.diagnosticDoingPlaceholder }),
        ("diagnosticExpectedLabel", { L10n.diagnosticExpectedLabel }),
        ("diagnosticExpectedPlaceholder", { L10n.diagnosticExpectedPlaceholder }),
        ("diagnosticSend", { L10n.diagnosticSend }),
        ("diagnosticSuccessTitle", { L10n.diagnosticSuccessTitle }),
        ("diagnosticSuccessDescription", { L10n.diagnosticSuccessDescription }),
        ("diagnosticTitle", { L10n.diagnosticTitle }),
        ("diagnosticSubtitle", { L10n.diagnosticSubtitle }),
        ("diagnosticDeviceSection", { L10n.diagnosticDeviceSection }),
        ("diagnosticLogSection", { L10n.diagnosticLogSection }),
        ("diagnosticLogEmpty", { L10n.diagnosticLogEmpty }),
        ("diagnosticShare", { L10n.diagnosticShare }),
        ("diagnosticCopy", { L10n.diagnosticCopy }),
        ("diagnosticCopied", { L10n.diagnosticCopied }),
    ]

    /// Words that legitimately read the same as English in a language (loan words, an address).
    private let sameAsEnglishAllowed: Set<String> = [
        "churchWebsite:de", "churchWebsite:pt",
        "contactEmailPlaceholder:ar", "contactEmailPlaceholder:ko", "contactEmailPlaceholder:zh",
        "contactMessageLabel:fr", "contactSection:fr",
        "supportSection:de", "supportSection:fr",
    ]

    func testEveryStringIsTranslatedInAllElevenLanguages() {
        LocalizedBundle.shared.select("en")
        let english = strings.map { $0.text() }
        XCTAssertEqual(strings.count, 57)
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            for (index, entry) in strings.enumerated() {
                let text = entry.text()
                XCTAssertFalse(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, "\(entry.name) [\(code)]")
                XCTAssertFalse(text.contains("%"), "\(entry.name) [\(code)] has a stray placeholder")
                if code != "en" && !sameAsEnglishAllowed.contains("\(entry.name):\(code)") {
                    XCTAssertNotEqual(text, english[index], "\(entry.name) [\(code)] is still English")
                }
            }
        }
    }

    func testTheFiveContactSubjectsAreDistinctInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            XCTAssertEqual(Set(ContactSubject.allCases.map { $0.title }).count, 5, code)
        }
    }

    func testTheEnglishWordingIsAndroids() {
        LocalizedBundle.shared.select("en")
        XCTAssertEqual(L10n.churchBannerText, "Looking for a faith community?")
        XCTAssertEqual(L10n.churchFind, "Find a Church")
        XCTAssertEqual(L10n.contactOpen, "Get in Touch")
        XCTAssertEqual(L10n.contactSend, "Send Message")
        XCTAssertEqual(L10n.contactSubjectBug, "Bug Report")
    }
}
