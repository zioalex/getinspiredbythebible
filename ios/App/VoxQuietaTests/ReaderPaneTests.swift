import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// The reader pane's chapter model (BITB-428): previous and next chapter, and loading again only
/// when the chapter or the translation changes.
@MainActor
final class ReaderPaneTests: XCTestCase {
    private func target(chapter: Int, book: String = "Psalms", verse: Int = 1, title: String = "Psalm 40:1") -> VerseTarget {
        return VerseTarget(book: book, chapter: chapter, verse: verse, verseEnd: nil, title: title)
    }

    private func preferences(translation: String = "") -> AppPreferences {
        let prefs = AppPreferences(defaults: TestSupport.makeDefaults(), languageCode: "en")
        if !translation.isEmpty { prefs.setPreferredTranslation(translation) }
        return prefs
    }

    private func makeAPI() -> TranslatingScriptureAPI {
        let api = TranslatingScriptureAPI()
        api.texts["kjv"] = [1: "One (KJV)", 2: "Two (KJV)"]
        api.texts["web"] = [1: "One (WEB)", 2: "Two (WEB)"]
        return api
    }

    // MARK: Neighbouring chapters

    func testThereIsNoPreviousChapterBelowChapterOne() {
        XCTAssertNil(VerseSheetViewModel.neighbour(of: target(chapter: 1), step: .previous, displayBook: nil))
        XCTAssertNotNil(VerseSheetViewModel.neighbour(of: target(chapter: 1), step: .next, displayBook: nil))
    }

    func testTheNeighbourKeepsTheEnglishBookKeyAndShowsTheLocalizedName() throws {
        let previous = try XCTUnwrap(
            VerseSheetViewModel.neighbour(of: target(chapter: 3), step: .previous, displayBook: "Salmi")
        )
        XCTAssertEqual(previous.book, "Psalms")
        XCTAssertEqual(previous.chapter, 2)
        XCTAssertEqual(previous.verse, 0)
        XCTAssertNil(previous.verseEnd)
        XCTAssertEqual(previous.title, "Salmi 2")
        let next = try XCTUnwrap(
            VerseSheetViewModel.neighbour(of: target(chapter: 3), step: .next, displayBook: nil)
        )
        XCTAssertEqual(next.chapter, 4)
        XCTAssertEqual(next.title, "Psalms 4")
    }

    func testPreviousIsOfferedFromChapterTwoOn() {
        let api = makeAPI()
        let first = VerseSheetViewModel(target: target(chapter: 1), api: api, preferences: preferences())
        let second = VerseSheetViewModel(target: target(chapter: 2), api: api, preferences: preferences())
        XCTAssertFalse(first.canShowPreviousChapter)
        XCTAssertTrue(second.canShowPreviousChapter)
    }

    func testShowingTheNextChapterRequestsItInTheSelectedTranslationWithNothingHighlighted() async throws {
        let api = makeAPI()
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(translation: "kjv"))
        await model.load()
        await model.showNeighbourChapter(.next)

        XCTAssertEqual(api.calls.count, 2)
        XCTAssertEqual(api.calls[1].book, "Psalms")
        XCTAssertEqual(api.calls[1].chapter, 41)
        XCTAssertEqual(api.calls[1].translation, "kjv")
        guard case .loaded(let content) = model.state else {
            return XCTFail("expected a loaded chapter")
        }
        XCTAssertEqual(content.chapter, 41)
        XCTAssertTrue(content.highlighted.isEmpty)
        XCTAssertNil(content.quote)
        XCTAssertNil(content.scrollTarget)
        XCTAssertEqual(model.target.chapter, 41)
    }

    func testPreviousChapterIsRefusedAtChapterOne() async {
        let api = makeAPI()
        let model = VerseSheetViewModel(target: target(chapter: 1), api: api, preferences: preferences(translation: "kjv"))
        await model.load()
        await model.showNeighbourChapter(.previous)
        XCTAssertEqual(api.calls.count, 1)
        XCTAssertEqual(model.target.chapter, 1)
        XCTAssertFalse(model.selectNeighbourChapter(.previous))
    }

    func testTheLocalizedBookNameTitlesTheNeighbour() async {
        let api = makeAPI()
        api.localizedBook = "Salmi"
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(translation: "kjv"))
        await model.load()
        XCTAssertTrue(model.selectNeighbourChapter(.previous))
        XCTAssertEqual(model.target.title, "Salmi 39")
        XCTAssertEqual(model.target.book, "Psalms")
    }

    func testAFailedNextChapterShowsTheRetryStateAndPreviousStillWorks() async {
        let api = makeAPI()
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(translation: "kjv"))
        await model.load()
        api.failure = URLError(.badServerResponse)
        await model.showNeighbourChapter(.next)
        XCTAssertEqual(model.state, .failed(.generic))
        XCTAssertTrue(model.canShowPreviousChapter)

        api.failure = nil
        await model.showNeighbourChapter(.previous)
        guard case .loaded(let content) = model.state else {
            return XCTFail("expected a loaded chapter")
        }
        XCTAssertEqual(content.chapter, 40)
    }

    // MARK: Loading only when needed

    func testLoadIfNeededDoesNotFetchTheSameChapterTwice() async {
        let api = makeAPI()
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(translation: "kjv"))
        await model.loadIfNeeded()
        await model.loadIfNeeded()
        XCTAssertEqual(api.calls.count, 1)
        XCTAssertEqual(model.loadedKey, model.currentKey)
    }

    func testChangingTheTranslationChangesTheKeyAndReloads() async {
        let api = makeAPI()
        let prefs = preferences(translation: "kjv")
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: prefs)
        await model.loadIfNeeded()
        let before = model.currentKey
        prefs.setPreferredTranslation("web")
        XCTAssertNotEqual(model.currentKey, before)
        await model.loadIfNeeded()
        XCTAssertEqual(api.calls.count, 2)
        XCTAssertEqual(api.calls[1].translation, "web")
        guard case .loaded(let content) = model.state else {
            return XCTFail("expected a loaded chapter")
        }
        XCTAssertEqual(content.verses.first?.text, "One (WEB)")
    }

    func testAFailedLoadIsRetriedByLoadIfNeeded() async {
        let api = makeAPI()
        api.failure = URLError(.badServerResponse)
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(translation: "kjv"))
        await model.loadIfNeeded()
        XCTAssertEqual(model.state, .failed(.generic))
        api.failure = nil
        await model.loadIfNeeded()
        XCTAssertEqual(api.calls.count, 2)
        if case .loaded = model.state {} else { XCTFail("expected a loaded chapter") }
    }

    // MARK: Late answers

    func testALateAnswerForTheLeftChapterIsNeitherShownNorCached() async throws {
        let api = GatedScriptureAPI()
        let cache = RecordingChapterCache()
        let model = VerseSheetViewModel(target: target(chapter: 40), api: api, preferences: preferences(), cache: cache)
        let first = Task { await model.load() }
        while api.waiting.count < 1 { await Task.yield() }
        XCTAssertTrue(model.selectNeighbourChapter(.next))

        api.release(0)
        await first.value
        XCTAssertTrue(cache.writtenChapters.isEmpty)
        XCTAssertNil(model.loadedKey)
        if case .loaded = model.state { XCTFail("chapter 40 must not show as chapter 41") }

        let second = Task { await model.load() }
        while api.waiting.count < 2 { await Task.yield() }
        api.release(1)
        await second.value
        XCTAssertEqual(cache.writtenChapters, [41])
        guard case .loaded(let content) = model.state else {
            return XCTFail("expected a loaded chapter")
        }
        XCTAssertEqual(content.chapter, 41)
    }
}

/// Holds every chapter request until the test releases it.
@MainActor
private final class GatedScriptureAPI: ScriptureAPI {
    private(set) var waiting: [CheckedContinuation<Void, Never>?] = []

    func translations() async throws -> [TranslationInfo] {
        return []
    }

    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse {
        await withCheckedContinuation { waiting.append($0) }
        return ChapterResponse(
            book: book,
            chapter: chapter,
            verses: [ChapterVerse(verse: 1, text: "text")],
            translation: "web",
            localizedBook: nil,
            translationName: "WEB"
        )
    }

    func release(_ index: Int) {
        waiting[index]?.resume()
        waiting[index] = nil
    }
}

@MainActor
private final class RecordingChapterCache: ChapterCaching {
    private(set) var writtenChapters: [Int] = []

    func read(translation: String, book: String, chapter: Int) -> ChapterResponse? {
        return nil
    }

    func write(_ response: ChapterResponse, translation: String, book: String, chapter: Int) {
        writtenChapters.append(chapter)
    }
}
