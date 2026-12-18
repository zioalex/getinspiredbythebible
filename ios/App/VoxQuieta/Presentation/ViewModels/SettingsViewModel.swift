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
