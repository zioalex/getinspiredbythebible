import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// One cross-language display case. `cite` is the exact span text the server would emit (same
/// reference style as ios/VoxQuietaCore/Tests CitationRendererTests); the app never parses it.
private struct DisplayCase {
    let language: String
    let prefix: String
    let cite: String
    let suffix: String
    let book: String
    let chapter: Int
    let verse: Int
    let verseEnd: Int?

    var message: String { return prefix + cite + suffix }

    var span: CitationSpan {
        return CitationSpan(text: cite, occurrence: 0, book: book, chapter: chapter, verse: verse, verseEnd: verseEnd)
    }
}

private let allLanguages = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

private let displayCases: [DisplayCase] = [
    DisplayCase(language: "en", prefix: "As ", cite: "John 3:16", suffix: " says, God so loved the world.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "en", prefix: "See (", cite: "John 3:16", suffix: ") for more.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "en", prefix: "Read ", cite: "Romans 8:28-30", suffix: " today.", book: "Romans", chapter: 8, verse: 28, verseEnd: 30),
    DisplayCase(language: "en", prefix: "In ", cite: "1 Corinthians 13:4", suffix: " love is patient.", book: "1 Corinthians", chapter: 13, verse: 4, verseEnd: nil),
    DisplayCase(language: "it", prefix: "Come dice ", cite: "Giovanni 3:16", suffix: ", Dio ha tanto amato il mondo.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "it", prefix: "[", cite: "Salmo 23:1", suffix: "]", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    DisplayCase(language: "de", prefix: "Das steht in ", cite: "Römer 13,1-2", suffix: " geschrieben.", book: "Romans", chapter: 13, verse: 1, verseEnd: 2),
    DisplayCase(language: "de", prefix: "Siehe ", cite: "1. Mose 1:1", suffix: " und mehr.", book: "Genesis", chapter: 1, verse: 1, verseEnd: nil),
    DisplayCase(language: "es", prefix: "(", cite: "Juan 3:16", suffix: ")", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "fr", prefix: "Voir ", cite: "Jean 3,16", suffix: " maintenant.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "pt", prefix: "Leia ", cite: "João 3:16", suffix: " com calma.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "ar", prefix: "قال الإنجيل في ", cite: "يوحنا ٣:١٦", suffix: " إن الله أحب العالم.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "ar", prefix: "(", cite: "المزامير 23:1", suffix: ")", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    DisplayCase(language: "ru", prefix: "Читайте ", cite: "1 Коринфянам 13:4", suffix: " сегодня.", book: "1 Corinthians", chapter: 13, verse: 4, verseEnd: nil),
    DisplayCase(language: "zh", prefix: "请阅读", cite: "约翰福音10:28", suffix: "来获得鼓励", book: "John", chapter: 10, verse: 28, verseEnd: nil),
    DisplayCase(language: "zh", prefix: "（", cite: "诗篇23：1", suffix: "）", book: "Psalms", chapter: 23, verse: 1, verseEnd: nil),
    DisplayCase(language: "zh", prefix: "", cite: "马太福音5：3～12", suffix: "。", book: "Matthew", chapter: 5, verse: 3, verseEnd: 12),
    DisplayCase(language: "hi", prefix: "आज पढ़ें ", cite: "यूहन्ना ५:२४", suffix: " में।", book: "John", chapter: 5, verse: 24, verseEnd: nil),
    DisplayCase(language: "hi", prefix: "देखें ", cite: "रोमियों 12:1-2", suffix: " में।", book: "Romans", chapter: 12, verse: 1, verseEnd: 2),
    DisplayCase(language: "ko", prefix: "읽어보세요 ", cite: "요한복음 3:16", suffix: " 말씀입니다.", book: "John", chapter: 3, verse: 16, verseEnd: nil),
    DisplayCase(language: "ko", prefix: "", cite: "요한복음 3：16", suffix: "", book: "John", chapter: 3, verse: 16, verseEnd: nil),
]

final class CitationDisplayTests: XCTestCase {
    private func links(in attributed: AttributedString) -> [(url: URL, text: String)] {
        var found: [(url: URL, text: String)] = []
        for run in attributed.runs {
            if let url = run.link {
                found.append((url: url, text: String(attributed[run.range].characters)))
            }
        }
        return found
    }

    func testCasesCoverAllElevenLanguages() {
        XCTAssertEqual(Set(displayCases.map { $0.language }), Set(allLanguages))
    }

    func testEveryLanguageShowsTheMessageUnchangedWithExactlyOneTappableCitation() {
        for item in displayCases {
            let rendered = MessageText.render(content: item.message, citations: [item.span])
            let label = "[\(item.language)] \(item.message)"

            XCTAssertEqual(String(rendered.attributed.characters), item.message, label)
            let found = links(in: rendered.attributed)
            guard found.count == 1 else {
                XCTFail("\(label): expected 1 link, got \(found.count)")
                continue
            }
            XCTAssertEqual(found[0].text, item.cite, label)
            XCTAssertEqual(
                rendered.target(for: found[0].url),
                VerseTarget(book: item.book, chapter: item.chapter, verse: item.verse, verseEnd: item.verseEnd, title: item.cite),
                label
            )
        }
    }

    func testRangeCitationsCarryTheLastVerse() {
        let item = displayCases.first { $0.verseEnd == 30 }!
        let rendered = MessageText.render(content: item.message, citations: [item.span])
        let target = rendered.targets.values.first
        XCTAssertEqual(target?.verse, 28)
        XCTAssertEqual(target?.lastVerse, 30)
    }

    func testAbsentCitationsRenderAsReadablePlainText() {
        let message = "God so loved the world (John 3:16)."
        let rendered = MessageText.render(content: message, citations: [])
        XCTAssertEqual(String(rendered.attributed.characters), message)
        XCTAssertTrue(links(in: rendered.attributed).isEmpty)
        XCTAssertTrue(rendered.targets.isEmpty)
    }

    func testMalformedSpansDegradeToPlainText() {
        let message = "Peace be with you."
        let stray = CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16)
        let empty = CitationSpan(text: "", occurrence: 0, book: "John", chapter: 3, verse: 16)
        let negative = CitationSpan(text: "Peace", occurrence: -1, book: "John", chapter: 3, verse: 16)
        let rendered = MessageText.render(content: message, citations: [stray, empty, negative])
        XCTAssertEqual(String(rendered.attributed.characters), message)
        XCTAssertTrue(links(in: rendered.attributed).isEmpty)
    }

    func testRepeatedReferenceLinksEveryOccurrence() {
        let message = "John 3:16 is short; John 3:16 is memorized."
        let spans = [
            CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16),
            CitationSpan(text: "John 3:16", occurrence: 1, book: "John", chapter: 3, verse: 16),
        ]
        let rendered = MessageText.render(content: message, citations: spans)
        XCTAssertEqual(links(in: rendered.attributed).count, 2)
        XCTAssertEqual(String(rendered.attributed.characters), message)
    }

    func testForeignLinksAreNotTreatedAsCitations() throws {
        let rendered = MessageText.render(content: "Hello", citations: [])
        let other = try XCTUnwrap(URL(string: "mailto:someone"))
        XCTAssertNil(rendered.target(for: other))
        XCTAssertNil(MessageText.segmentIndex(from: other))
        XCTAssertEqual(MessageText.segmentIndex(from: try XCTUnwrap(URL(string: "vqverse:7"))), 7)
    }

    // MARK: Legal links (locale mapping, mirrors Android LegalUrls.kt)

    func testWebLocaleMappingCoversAllElevenLanguages() {
        for language in allLanguages {
            XCTAssertEqual(LegalLinks.webLocale(for: language), language)
        }
        XCTAssertEqual(LegalLinks.webLocale(for: "zh-Hant"), "zh")
        XCTAssertEqual(LegalLinks.webLocale(for: "en_US"), "en")
        XCTAssertEqual(LegalLinks.webLocale(for: "xx"), "en")
    }

    func testLegalLinkPathsAndMissingBase() {
        let base = TestSupport.makeURL(host: "web-host")
        XCTAssertEqual(LegalLinks.url(for: .privacy, languageCode: "ko", base: base)?.path, "/ko/privacy")
        XCTAssertEqual(LegalLinks.url(for: .terms, languageCode: "xx", base: base)?.path, "/en/terms")
        XCTAssertEqual(LegalLinks.url(for: .about, languageCode: "en", base: base)?.path, "/en/about")
        XCTAssertNil(LegalLinks.url(for: .about, languageCode: "en", base: nil))
    }
}

@MainActor
final class VerseAndSettingsViewModelTests: XCTestCase {
    private func chapter() -> ChapterResponse {
        return ChapterResponse(
            book: "John",
            chapter: 3,
            verses: [
                ChapterVerse(verse: 15, text: "Fifteen."),
                ChapterVerse(verse: 16, text: "Sixteen."),
                ChapterVerse(verse: 17, text: "Seventeen."),
            ],
            translation: "kjv",
            localizedBook: nil,
            translationName: "King James Version"
        )
    }

    private func loadedContent(_ model: VerseSheetViewModel) -> ChapterContent? {
        if case .loaded(let content) = model.state { return content }
        return nil
    }

    func testSingleVerseLoadsTheWholeChapterWithTheVerseHighlighted() async throws {
        let api = FakeScriptureAPI()
        api.chapterResult = .success(chapter())
        let preferences = TestSupport.makePreferences()
        preferences.setPreferredTranslation("kjv")
        let target = VerseTarget(book: "John", chapter: 3, verse: 16, verseEnd: nil, title: "John 3:16")
        let model = VerseSheetViewModel(target: target, api: api, preferences: preferences)

        await model.load()

        let content = try XCTUnwrap(loadedContent(model))
        XCTAssertEqual(content.verses.map { $0.verse }, [15, 16, 17])
        XCTAssertEqual(content.highlighted, [16])
        XCTAssertEqual(content.quote, "Sixteen.")
        XCTAssertEqual(content.scrollTarget, 16)
        XCTAssertEqual(content.translationLabel, "KJV")
        XCTAssertEqual(content.header, "John 3")
        XCTAssertEqual(api.chapterCalls.first?.translation, "kjv")
        XCTAssertEqual(api.chapterCalls.first?.book, "John")
        XCTAssertEqual(api.chapterCalls.first?.chapter, 3)
    }

    func testRangeHighlightsEveryVerseAndEmptyTranslationIsOmitted() async throws {
        let api = FakeScriptureAPI()
        api.chapterResult = .success(chapter())
        let target = VerseTarget(book: "John", chapter: 3, verse: 16, verseEnd: 17, title: "John 3:16-17")
        let model = VerseSheetViewModel(target: target, api: api, preferences: TestSupport.makePreferences())

        await model.load()

        let content = try XCTUnwrap(loadedContent(model))
        XCTAssertEqual(content.highlighted, [16, 17])
        XCTAssertEqual(content.quote, "16 Sixteen.\n17 Seventeen.")
        XCTAssertNil(api.chapterCalls.first?.translation)
    }

    func testFailureShowsTheFailedStateAndAMissingVerseStillShowsTheChapter() async throws {
        let failing = FakeScriptureAPI()
        failing.chapterResult = .failure(URLError(.notConnectedToInternet))
        let target = VerseTarget(book: "John", chapter: 3, verse: 16, verseEnd: nil, title: "John 3:16")
        let offline = VerseSheetViewModel(target: target, api: failing, preferences: TestSupport.makePreferences())
        await offline.load()
        XCTAssertEqual(offline.state, .failed(.offline))

        let sparse = FakeScriptureAPI()
        sparse.chapterResult = .success(chapter())
        let missing = VerseTarget(book: "John", chapter: 3, verse: 99, verseEnd: nil, title: "John 3:99")
        let model = VerseSheetViewModel(target: missing, api: sparse, preferences: TestSupport.makePreferences())
        await model.load()
        let content = try XCTUnwrap(loadedContent(model))
        XCTAssertTrue(content.highlighted.isEmpty)
        XCTAssertNil(content.quote)
        XCTAssertNil(content.scrollTarget)
        XCTAssertEqual(content.verses.count, 3)
    }

    func testSettingsListsOnlyTranslationsForTheUILanguage() async {
        let api = FakeScriptureAPI()
        api.translationsResult = .success([
            TranslationInfo(code: "kjv", name: "King James", language: "English", languageCode: "en"),
            TranslationInfo(code: "cei", name: "CEI", language: "Italiano", languageCode: "it"),
        ])
        let model = SettingsViewModel(api: api, languageCode: "en")
        await model.load()
        XCTAssertEqual(model.translations.map { $0.code }, ["kjv"])
        XCTAssertFalse(model.loadFailed)
        XCTAssertFalse(model.isLoading)
    }

    func testSettingsReportsALoadFailureWithoutCrashing() async {
        let api = FakeScriptureAPI()
        api.translationsResult = .failure(APIError.notConfigured)
        let model = SettingsViewModel(api: api, languageCode: "en")
        await model.load()
        XCTAssertTrue(model.loadFailed)
        XCTAssertTrue(model.translations.isEmpty)
    }
}
