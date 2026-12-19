import Foundation
import Observation

@MainActor
@Observable
final class SettingsViewModel {
    private(set) var translations: [TranslationInfo] = []
    private(set) var isLoading = false
    private(set) var loadFailed = false

    @ObservationIgnored private let api: any ScriptureAPI
    @ObservationIgnored private let languageCode: String

    init(api: any ScriptureAPI, languageCode: String) {
        self.api = api
        self.languageCode = languageCode
    }

    /// Loads the translations offered for the UI language (Android filters the same way).
    func load() async {
        isLoading = true
        loadFailed = false
        do {
            let all = try await api.translations()
            translations = all.filter { $0.languageCode == languageCode }
        } catch {
            loadFailed = true
        }
        isLoading = false
    }
}

/// The rows of a Bible-version picker, shared by Settings and the header's version sheet so both
/// offer the same choices: Auto (empty code), the saved choice when it is not in the loaded list
/// (filtered or not yet loaded), then every translation.
enum TranslationChoices {
    struct Choice: Equatable {
        let code: String
        /// nil for the "Auto" row, whose name is the localized `L10n.translationDefault`.
        let name: String?
    }

    static func options(saved: String, translations: [TranslationInfo]) -> [Choice] {
        var result = [Choice(code: "", name: nil)]
        if !saved.isEmpty && !translations.contains(where: { $0.code == saved }) {
            result.append(Choice(code: saved, name: saved))
        }
        for translation in translations {
            result.append(Choice(code: translation.code, name: translation.name))
        }
        return result
    }
}
