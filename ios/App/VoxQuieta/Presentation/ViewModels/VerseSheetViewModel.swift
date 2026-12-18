import Foundation
import Observation

/// Loads the text of one tapped citation for the user's selected translation.
@MainActor
@Observable
final class VerseSheetViewModel {
    enum State: Equatable {
        case loading
        case loaded(String)
        case failed
    }

    let target: VerseTarget
    private(set) var state: State = .loading
    private(set) var translationName: String?

    @ObservationIgnored private let api: any ScriptureAPI
    @ObservationIgnored private let preferences: any ChatPreferences

    init(target: VerseTarget, api: any ScriptureAPI, preferences: any ChatPreferences) {
        self.target = target
        self.api = api
        self.preferences = preferences
    }

    func load() async {
        state = .loading
        let translation = preferences.preferredTranslation
        do {
            let chapter = try await api.chapter(
                book: target.book,
                chapter: target.chapter,
                translation: translation.isEmpty ? nil : translation,
                language: preferences.languageCode
            )
            let selected = chapter.verses.filter { $0.verse >= target.verse && $0.verse <= target.lastVerse }
            if selected.isEmpty {
                state = .failed
                return
            }
            translationName = chapter.translationName ?? chapter.translation
            if selected.count == 1 {
                state = .loaded(selected[0].text)
            } else {
                state = .loaded(selected.map { "\($0.verse) \($0.text)" }.joined(separator: "\n"))
            }
        } catch {
            state = .failed
        }
    }
}
