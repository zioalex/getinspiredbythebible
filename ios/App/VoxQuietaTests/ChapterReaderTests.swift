import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// A scripture API whose chapter text depends on the translation asked for, so a test can prove
/// the reader sends the user's translation and shows what came back (nothing hardcoded).
final class TranslatingScriptureAPI: ScriptureAPI {
    var texts: [String: [Int: String]] = [:]
    var localizedBook: String?
    var failure: Error?
    private(set) var calls: [(book: String, chapter: Int, translation: String?, language: String?)] = []

    func translations() async throws -> [TranslationInfo] {
        return []
    }

    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse {
        calls.append((book: book, chapter: chapter, translation: translation, language: language))
        if let failure = failure { throw failure }
        let code = translation ?? "auto"
        let verses = (texts[code] ?? [:]).keys.sorted().map { number in
            ChapterVerse(verse: number, text: texts[code]?[number] ?? "")
        }
        return ChapterResponse(
            book: book,
            chapter: chapter,
            verses: verses,
            translation: code,
            localizedBook: localizedBook,
            translationName: code.uppercased() + " name"
        )
    }
}

/// The chapter reader's state machine, highlighting, translation faithfulness and offline use.
@MainActor
final class ChapterReaderTests: XCTestCase {
    /// A fresh temporary folder per test, removed when the test ends.
    private lazy var directory: URL = {
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("vq-chapter-tests-" + UUID().uuidString, isDirectory: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: url) }
        return url
    }()

    private func target(_ verse: Int, end: Int? = nil, book: String = "Psalms", chapter: Int = 40) -> VerseTarget {
        return VerseTarget(book: book, chapter: chapter, verse: verse, verseEnd: end, title: "ref")
    }

    private func chapterText(count: Int, prefix: String = "Verse") -> [Int: String] {
        var result: [Int: String] = [:]
        for number in 1...count {
            result[number] = prefix + " " + String(number)
        }
        return result
    }

    private func content(_ model: VerseSheetViewModel) -> ChapterContent? {
        if case .loaded(let value) = model.state { return value }
        return nil
    }

    private func preferences(language: String = "en", translation: String = "") -> AppPreferences {
        let prefs = AppPreferences(defaults: TestSupport.makeDefaults(), languageCode: language)
        if !translation.isEmpty { prefs.setPreferredTranslation(translation) }
        return prefs
    }

    // MARK: Translation faithfulness

    func testTheSelectedTranslationIsSentAndItsTextIsShown() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["kjv"] = [12: "innumerable evils (KJV)", 13: "Be pleased (KJV)"]
        api.texts["web"] = [12: "countless evils (WEB)", 13: "Be pleased, LORD (WEB)"]

        let kjv = VerseSheetViewModel(target: target(12), api: api, preferences: preferences(translation: "kjv"))
        await kjv.load()
        let web = VerseSheetViewModel(target: target(12), api: api, preferences: preferences(translation: "web"))
        await web.load()

        XCTAssertEqual(api.calls.map { $0.translation }, ["kjv", "web"])
        let kjvContent = try XCTUnwrap(content(kjv))
        let webContent = try XCTUnwrap(content(web))
        XCTAssertEqual(kjvContent.quote, "innumerable evils (KJV)")
        XCTAssertEqual(webContent.quote, "countless evils (WEB)")
        XCTAssertEqual(kjvContent.translationLabel, "KJV")
        XCTAssertEqual(webContent.translationLabel, "WEB")
        XCTAssertNotEqual(kjvContent.verses, webContent.verses)
        // The verse after the cited one is in the same chapter view (the owner's Psalm case).
        XCTAssertEqual(kjvContent.verses.map { $0.verse }, [12, 13])
        XCTAssertEqual(kjvContent.highlighted, [12])
    }

    func testNoTranslationSendsNoneAndTheCacheKeyCarriesTheLanguage() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["auto"] = [1: "One"]
        let cache = ChapterCache(directory: directory)
        let model = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(language: "it"), cache: cache)
        await model.load()
        XCTAssertNil(api.calls.first?.translation)
        XCTAssertEqual(api.calls.first?.language, "it")
        XCTAssertNotNil(cache.read(translation: "auto-it", book: "Psalms", chapter: 40))
        XCTAssertNil(cache.read(translation: "auto-en", book: "Psalms", chapter: 40))
    }

    // MARK: Localized book names, all 11 languages

    func testEveryLanguageSendsTheEnglishBookAndShowsTheLocalizedHeader() async throws {
        let names: [String: String] = [
            "en": "Psalms", "it": "Salmi", "de": "Psalmen", "es": "Salmos", "fr": "Psaumes", "pt": "Salmos",
            "ar": "المزامير", "ru": "Псалмы", "zh": "诗篇", "hi": "भजन संहिता", "ko": "시편",
        ]
        XCTAssertEqual(names.count, 11)
        for (code, localized) in names {
            let api = TranslatingScriptureAPI()
            api.texts["web"] = [12: "text", 13: "more"]
            api.localizedBook = localized
            // The citation carries the English name even though the message text was localized.
            let citation = VerseTarget(book: "Psalms", chapter: 40, verse: 12, verseEnd: nil, title: localized + " 40:12")
            let model = VerseSheetViewModel(
                target: citation,
                api: api,
                preferences: preferences(language: code, translation: "web")
            )
            await model.load()
            XCTAssertEqual(api.calls.first?.book, "Psalms", code)
            XCTAssertEqual(api.calls.first?.language, code, code)
            let loaded = try XCTUnwrap(content(model), code)
            XCTAssertEqual(loaded.header, localized + " 40", code)
        }
    }

    func testTheEnglishNameIsTheHeaderWhenTheServerSendsNoLocalizedOne() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = [1: "One"]
        let model = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(translation: "web"))
        await model.load()
        XCTAssertEqual(content(model)?.header, "Psalms 40")
    }

    // MARK: Highlighting

    func testWholeRangeIsHighlightedAndScrolledTo() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 20)
        let model = VerseSheetViewModel(target: target(12, end: 14), api: api, preferences: preferences(translation: "web"))
        await model.load()
        let loaded = try XCTUnwrap(content(model))
        XCTAssertEqual(loaded.highlighted, [12, 13, 14])
        XCTAssertEqual(loaded.scrollTarget, 12)
        XCTAssertEqual(loaded.quote, "12 Verse 12\n13 Verse 13\n14 Verse 14")
        XCTAssertEqual(loaded.verses.count, 20, "the whole chapter is listed")
    }

    func testSingleVerseAtTheChapterEnd() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 17)
        let model = VerseSheetViewModel(target: target(17), api: api, preferences: preferences(translation: "web"))
        await model.load()
        let loaded = try XCTUnwrap(content(model))
        XCTAssertEqual(loaded.highlighted, [17])
        XCTAssertEqual(loaded.quote, "Verse 17")
    }

    func testRangeRunningPastTheChapterEndHighlightsWhatExists() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 17)
        let model = VerseSheetViewModel(target: target(16, end: 20), api: api, preferences: preferences(translation: "web"))
        await model.load()
        let loaded = try XCTUnwrap(content(model))
        XCTAssertEqual(loaded.highlighted, [16, 17])
        XCTAssertEqual(loaded.quote, "16 Verse 16\n17 Verse 17")
    }

    func testAReversedRangeHighlightsTheSingleVerse() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 10)
        let model = VerseSheetViewModel(target: target(5, end: 3), api: api, preferences: preferences(translation: "web"))
        await model.load()
        XCTAssertEqual(content(model)?.highlighted, [5])
    }

    // MARK: Placeholder text

    func testThePlaceholderHelperMatchesAndroid() {
        XCTAssertTrue(VerseList.isPlaceholder(nil))
        XCTAssertTrue(VerseList.isPlaceholder(""))
        XCTAssertTrue(VerseList.isPlaceholder("   "))
        XCTAssertTrue(VerseList.isPlaceholder("////"))
        XCTAssertTrue(VerseList.isPlaceholder("_ - … ¶"))
        XCTAssertTrue(VerseList.isPlaceholder("。「」"))
        XCTAssertFalse(VerseList.isPlaceholder("For God so loved"))
        XCTAssertFalse(VerseList.isPlaceholder("//a//"))
        XCTAssertFalse(VerseList.isPlaceholder("神"))
        XCTAssertFalse(VerseList.isPlaceholder("१२"))
    }

    func testTheQuoteIsHiddenForPlaceholderTextButTheChapterStillShows() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = [1: "One", 2: "////", 3: "Three"]
        let model = VerseSheetViewModel(target: target(2), api: api, preferences: preferences(translation: "web"))
        await model.load()
        let loaded = try XCTUnwrap(content(model))
        XCTAssertNil(loaded.quote)
        XCTAssertEqual(loaded.highlighted, [2])
        XCTAssertEqual(loaded.verses.count, 3)

        let emptyText = TranslatingScriptureAPI()
        emptyText.texts["web"] = [1: "", 2: "Two"]
        let second = VerseSheetViewModel(target: target(1), api: emptyText, preferences: preferences(translation: "web"))
        await second.load()
        XCTAssertNil(content(second)?.quote)
    }

    func testARangeQuoteSkipsOnlyThePlaceholderVerses() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = [1: "One", 2: "////", 3: "Three"]
        let model = VerseSheetViewModel(target: target(1, end: 3), api: api, preferences: preferences(translation: "web"))
        await model.load()
        XCTAssertEqual(content(model)?.quote, "1 One\n3 Three")
    }

    // MARK: State machine

    func testStartsLoadingThenLoadsAndRetryRecovers() async throws {
        let api = TranslatingScriptureAPI()
        api.texts["web"] = [1: "One"]
        api.failure = APIError.http(status: 500, body: "")
        let model = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(translation: "web"))
        XCTAssertEqual(model.state, .loading)

        await model.load()
        XCTAssertEqual(model.state, .failed(.generic))

        api.failure = nil
        await model.load()
        XCTAssertNotNil(content(model))
        XCTAssertEqual(api.calls.count, 2)
    }

    func testAnEmptyChapterIsAFailureNotABlankSheet() async throws {
        let api = TranslatingScriptureAPI()
        let model = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(translation: "web"))
        await model.load()
        XCTAssertEqual(model.state, .failed(.generic))
    }

    func testOfflineClassificationUsesTheSameCodesAsTheChat() {
        let offline: [URLError.Code] = [
            .notConnectedToInternet, .networkConnectionLost, .timedOut, .cannotConnectToHost, .cannotFindHost, .dataNotAllowed,
        ]
        for code in offline {
            XCTAssertTrue(VerseSheetViewModel.isOffline(URLError(code)), "\(code)")
        }
        XCTAssertFalse(VerseSheetViewModel.isOffline(URLError(.badServerResponse)))
        XCTAssertFalse(VerseSheetViewModel.isOffline(APIError.http(status: 500, body: "")))
    }

    // MARK: Offline

    func testNetworkFailureWithACachedChapterShowsIt() async throws {
        let cache = ChapterCache(directory: directory)
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 5)
        let first = VerseSheetViewModel(target: target(3), api: api, preferences: preferences(translation: "web"), cache: cache)
        await first.load()
        XCTAssertEqual(content(first)?.fromCache, false)

        api.failure = URLError(.notConnectedToInternet)
        let second = VerseSheetViewModel(target: target(3), api: api, preferences: preferences(translation: "web"), cache: cache)
        await second.load()
        let loaded = try XCTUnwrap(content(second))
        XCTAssertTrue(loaded.fromCache)
        XCTAssertEqual(loaded.highlighted, [3])
        XCTAssertEqual(loaded.verses.count, 5)
    }

    func testNetworkFailureWithoutACacheHitShowsTheOfflineMessageState() async throws {
        let cache = ChapterCache(directory: directory)
        let api = TranslatingScriptureAPI()
        api.failure = URLError(.notConnectedToInternet)
        let model = VerseSheetViewModel(target: target(3), api: api, preferences: preferences(translation: "web"), cache: cache)
        await model.load()
        XCTAssertEqual(model.state, .failed(.offline))
    }

    func testTheCacheIsKeyedByTranslationSoAnotherTranslationIsAMiss() async throws {
        let cache = ChapterCache(directory: directory)
        let api = TranslatingScriptureAPI()
        api.texts["web"] = chapterText(count: 3)
        let online = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(translation: "web"), cache: cache)
        await online.load()

        api.failure = URLError(.notConnectedToInternet)
        let other = VerseSheetViewModel(target: target(1), api: api, preferences: preferences(translation: "kjv"), cache: cache)
        await other.load()
        XCTAssertEqual(other.state, .failed(.offline))
    }

    func testTheOfflineAndGenericTextsExistInEveryLanguage() {
        defer { LocalizedBundle.shared.select("en") }
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            XCTAssertFalse(L10n.errorOffline.isEmpty, code)
            XCTAssertFalse(L10n.verseFailed.isEmpty, code)
            XCTAssertFalse(L10n.verseReadChapter.isEmpty, code)
        }
    }
}

/// The offline chapter cache: plain files, capped, oldest-read evicted.
@MainActor
final class ChapterCacheTests: XCTestCase {
    private var tick = 0
    private lazy var directory: URL = {
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("vq-cache-tests-" + UUID().uuidString, isDirectory: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: url) }
        return url
    }()

    /// A clock that moves one second on every call, so file dates are strictly ordered.
    private func makeCache(limit: Int = 100) -> ChapterCache {
        return ChapterCache(directory: directory, limit: limit, now: { [unowned self] in
            self.tick += 1
            return Date(timeIntervalSince1970: 1_700_000_000 + Double(self.tick))
        })
    }

    private func response(_ chapter: Int, text: String = "Text") -> ChapterResponse {
        return ChapterResponse(
            book: "John",
            chapter: chapter,
            verses: [ChapterVerse(verse: 1, text: text)],
            translation: "web",
            localizedBook: "Giovanni",
            translationName: "World English Bible"
        )
    }

    func testMissThenHitRoundTripsEveryField() {
        let cache = makeCache()
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 3))
        cache.write(response(3), translation: "web", book: "John", chapter: 3)
        XCTAssertEqual(cache.read(translation: "web", book: "John", chapter: 3), response(3))
        XCTAssertNil(cache.read(translation: "kjv", book: "John", chapter: 3))
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 4))
        XCTAssertNil(cache.read(translation: "web", book: "Luke", chapter: 3))
    }

    func testAWriteReplacesTheSameKey() {
        let cache = makeCache()
        cache.write(response(3, text: "old"), translation: "web", book: "John", chapter: 3)
        cache.write(response(3, text: "new"), translation: "web", book: "John", chapter: 3)
        XCTAssertEqual(cache.storedCount, 1)
        XCTAssertEqual(cache.read(translation: "web", book: "John", chapter: 3)?.verses.first?.text, "new")
    }

    func testTheOldestChapterIsEvictedWhenTheCapIsExceeded() {
        let cache = makeCache(limit: 3)
        for chapter in 1...3 {
            cache.write(response(chapter), translation: "web", book: "John", chapter: chapter)
        }
        cache.write(response(4), translation: "web", book: "John", chapter: 4)
        XCTAssertEqual(cache.storedCount, 3)
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 1), "the oldest is gone")
        XCTAssertNotNil(cache.read(translation: "web", book: "John", chapter: 2))
        XCTAssertNotNil(cache.read(translation: "web", book: "John", chapter: 4))
    }

    func testReadingAChapterKeepsItFromBeingEvicted() {
        let cache = makeCache(limit: 3)
        for chapter in 1...3 {
            cache.write(response(chapter), translation: "web", book: "John", chapter: chapter)
        }
        XCTAssertNotNil(cache.read(translation: "web", book: "John", chapter: 1), "touch chapter 1")
        cache.write(response(4), translation: "web", book: "John", chapter: 4)
        XCTAssertNotNil(cache.read(translation: "web", book: "John", chapter: 1))
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 2), "now the least recently read")
    }

    func testTheDefaultCapIsOneHundred() {
        XCTAssertEqual(ChapterCache.defaultLimit, 100)
        let cache = makeCache()
        for chapter in 1...101 {
            cache.write(response(chapter), translation: "web", book: "Psalms", chapter: chapter)
        }
        XCTAssertEqual(cache.storedCount, 100)
        XCTAssertNil(cache.read(translation: "web", book: "Psalms", chapter: 1))
        XCTAssertNotNil(cache.read(translation: "web", book: "Psalms", chapter: 101))
    }

    func testACorruptFileIsAMissAndIsCleared() throws {
        let cache = makeCache()
        cache.write(response(3), translation: "web", book: "John", chapter: 3)
        let name = ChapterCache.fileName(translation: "web", book: "John", chapter: 3)
        let url = directory.appendingPathComponent(name)
        try Data("{not json".utf8).write(to: url)
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 3))
        XCTAssertEqual(cache.storedCount, 0)
        // And it can be written again afterwards.
        cache.write(response(3), translation: "web", book: "John", chapter: 3)
        XCTAssertNotNil(cache.read(translation: "web", book: "John", chapter: 3))
    }

    func testFileNamesAreSanitised() {
        let name = ChapterCache.fileName(translation: "../We b", book: "1 John/../x", chapter: 2)
        XCTAssertFalse(name.contains("/"))
        XCTAssertFalse(name.contains(" "))
        XCTAssertFalse(name.contains(".."))
        XCTAssertTrue(name.hasSuffix(".json"))
        XCTAssertEqual(ChapterCache.fileName(translation: "WEB", book: "1 John", chapter: 2), "web__1_john__2.json")
        XCTAssertNotEqual(
            ChapterCache.fileName(translation: "web", book: "John", chapter: 1),
            ChapterCache.fileName(translation: "web", book: "John", chapter: 11)
        )
    }

    func testAnUnwritableDirectoryNeverCrashes() {
        let blocker = FileManager.default.temporaryDirectory.appendingPathComponent("vq-file-" + UUID().uuidString)
        FileManager.default.createFile(atPath: blocker.path, contents: Data("x".utf8))
        defer { try? FileManager.default.removeItem(at: blocker) }
        let cache = ChapterCache(directory: blocker.appendingPathComponent("sub"))
        cache.write(response(1), translation: "web", book: "John", chapter: 1)
        XCTAssertNil(cache.read(translation: "web", book: "John", chapter: 1))
    }
}
