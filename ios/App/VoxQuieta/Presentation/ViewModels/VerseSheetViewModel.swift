import Foundation
import Observation

/// What the chapter reader shows once a chapter is in hand.
struct ChapterContent: Equatable {
    /// Localized book name when the server sent one, else the English name.
    let book: String
    let chapter: Int
    /// Text of the translation chip (the translation code, upper case).
    let translationLabel: String
    let verses: [ChapterVerse]
    /// The verse numbers of the cited range that exist in this chapter.
    let highlighted: Set<Int>
    /// The cited text for the highlighted quote; nil when it is empty or placeholder data.
    let quote: String?
    /// True when the text came from the offline cache because the request failed.
    let fromCache: Bool

    var header: String {
        return book + " " + String(chapter)
    }

    /// The verse to scroll into view: the first of the cited range.
    var scrollTarget: Int? {
        return highlighted.min()
    }
}

/// Loads the chapter of one tapped citation for the user's selected translation, mirrors Android
/// `ChatViewModel.loadChapter` and `VerseDetailBottomSheet`: the chapter loads on open, the
/// whole cited range is highlighted, and a failed load offers a retry.
@MainActor
@Observable
final class VerseSheetViewModel {
    enum FailureKind: Equatable {
        /// No network (and nothing cached): shows the Android `error_network` text.
        case offline
        case generic
    }

    enum State: Equatable {
        case loading
        case loaded(ChapterContent)
        case failed(FailureKind)
    }

    /// Which chapter is shown, for which translation and language. A change means the text on
    /// screen is stale and must load again (BITB-428, the reader pane).
    struct ReaderLoadKey: Equatable {
        let targetId: String
        let translation: String
        let language: String
    }

    /// Previous or next chapter in the reader pane.
    enum ChapterStep {
        case previous
        case next
    }

    private(set) var target: VerseTarget
    private(set) var state: State = .loading
    /// The key of the last finished load (loaded or failed); nil before the first one.
    private(set) var loadedKey: ReaderLoadKey?

    @ObservationIgnored private let api: any ScriptureAPI
    @ObservationIgnored private let preferences: any ChatPreferences
    @ObservationIgnored private let cache: any ChapterCaching

    init(
        target: VerseTarget,
        api: any ScriptureAPI,
        preferences: any ChatPreferences,
        cache: any ChapterCaching = NoChapterCache()
    ) {
        self.target = target
        self.api = api
        self.preferences = preferences
        self.cache = cache
    }

    /// What a load started now would fetch.
    var currentKey: ReaderLoadKey {
        return ReaderLoadKey(
            targetId: target.id,
            translation: preferences.preferredTranslation,
            language: preferences.languageCode
        )
    }

    /// Loads unless the chapter on screen is already the one for the current key. The reader pane
    /// calls this whenever it appears, so a layout change does not fetch again but a new target or
    /// a new translation does.
    func loadIfNeeded() async {
        if loadedKey == currentKey, case .loaded = state { return }
        await load()
    }

    /// The previous chapter exists below chapter 1 only; the next one is always offered (chapter
    /// counts are BITB-435: a chapter past the end fails into the retry state, and Previous works).
    var canShowPreviousChapter: Bool {
        return target.chapter > 1
    }

    /// The chapter before or after `target`: no verse is highlighted and no quote shows, so the
    /// chapter opens at its top. Nil below chapter 1. `displayBook` is the localized book name when
    /// known; the request keeps the English `book` key.
    static func neighbour(of target: VerseTarget, step: ChapterStep, displayBook: String?) -> VerseTarget? {
        let number = step == .previous ? target.chapter - 1 : target.chapter + 1
        if number < 1 { return nil }
        return VerseTarget(
            book: target.book,
            chapter: number,
            verse: 0,
            verseEnd: nil,
            title: (displayBook ?? target.book) + " " + String(number)
        )
    }

    /// Points the reader at the previous or next chapter without loading it: the pane's task sees
    /// the new key and loads once. False (and nothing changes) below chapter 1.
    @discardableResult
    func selectNeighbourChapter(_ step: ChapterStep) -> Bool {
        var displayBook: String?
        if case .loaded(let content) = state {
            displayBook = content.book
        }
        guard let next = VerseSheetViewModel.neighbour(of: target, step: step, displayBook: displayBook) else {
            return false
        }
        target = next
        return true
    }

    /// Selects the neighbouring chapter and loads it.
    func showNeighbourChapter(_ step: ChapterStep) async {
        if selectNeighbourChapter(step) {
            await load()
        }
    }

    func load() async {
        state = .loading
        let translation = preferences.preferredTranslation
        let language = preferences.languageCode
        let key = currentKey
        let cacheTranslation = VerseSheetViewModel.cacheKeyTranslation(translation, language: language)
        do {
            // The citation carries the English book name the endpoint is keyed by; the
            // selected translation is sent as is (nothing is hardcoded here).
            let chapter = try await api.chapter(
                book: target.book,
                chapter: target.chapter,
                translation: translation.isEmpty ? nil : translation,
                language: language
            )
            // Previous or Next may have moved `target` while this was in flight: a result for
            // another chapter is dropped, never shown or cached.
            guard key == currentKey else { return }
            if chapter.verses.isEmpty {
                state = .failed(.generic)
                loadedKey = key
                return
            }
            cache.write(chapter, translation: cacheTranslation, book: target.book, chapter: target.chapter)
            state = .loaded(content(from: chapter, requestedTranslation: translation, fromCache: false))
            loadedKey = key
        } catch {
            if Task.isCancelled && (error is CancellationError || (error as? URLError)?.code == .cancelled) {
                return
            }
            guard key == currentKey else { return }
            if let cached = cache.read(translation: cacheTranslation, book: target.book, chapter: target.chapter),
               !cached.verses.isEmpty {
                state = .loaded(content(from: cached, requestedTranslation: translation, fromCache: true))
            } else {
                state = .failed(VerseSheetViewModel.isOffline(error) ? .offline : .generic)
            }
            loadedKey = key
        }
    }

    /// With no explicit translation the server picks one for the UI language, so the cache key
    /// carries the language instead of a translation code.
    static func cacheKeyTranslation(_ translation: String, language: String) -> String {
        return translation.isEmpty ? "auto-" + language : translation
    }

    /// Same set of codes the chat treats as "no network".
    static func isOffline(_ error: Error) -> Bool {
        guard let url = error as? URLError else { return false }
        switch url.code {
        case .notConnectedToInternet, .networkConnectionLost, .timedOut,
             .cannotConnectToHost, .cannotFindHost, .dataNotAllowed:
            return true
        default:
            return false
        }
    }

    // MARK: Internals

    private func content(from chapter: ChapterResponse, requestedTranslation: String, fromCache: Bool) -> ChapterContent {
        let inRange = chapter.verses.filter { $0.verse >= target.verse && $0.verse <= target.lastVerse }
        let highlighted = Set(inRange.map { $0.verse })
        return ChapterContent(
            book: chapter.localizedBook ?? chapter.book,
            chapter: chapter.chapter,
            translationLabel: translationLabel(chapter: chapter, requested: requestedTranslation),
            verses: chapter.verses,
            highlighted: highlighted,
            quote: VerseSheetViewModel.quote(from: inRange),
            fromCache: fromCache
        )
    }

    private func translationLabel(chapter: ChapterResponse, requested: String) -> String {
        if let code = chapter.translation, !code.isEmpty {
            return code.uppercased()
        }
        if !requested.isEmpty {
            return requested.uppercased()
        }
        return chapter.translationName ?? ""
    }

    /// The cited text: one verse as is, a range as numbered lines. Placeholder verses are left
    /// out, and nothing is returned when none is left.
    static func quote(from verses: [ChapterVerse]) -> String? {
        let real = verses.filter { !VerseList.isPlaceholder($0.text) }
        if real.isEmpty { return nil }
        if verses.count == 1 {
            return real[0].text
        }
        return real.map { String($0.verse) + " " + $0.text }.joined(separator: "\n")
    }
}
