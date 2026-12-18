import SwiftUI

/// Language, translation and theme pickers plus the Privacy / Terms / About links. No donate entry.
@MainActor
struct SettingsView: View {
    @State private var model: SettingsViewModel
    let preferences: AppPreferences
    let frontendURL: URL?
    @Environment(\.dismiss) private var dismiss

    init(model: SettingsViewModel, preferences: AppPreferences, frontendURL: URL?) {
        _model = State(initialValue: model)
        self.preferences = preferences
        self.frontendURL = frontendURL
    }

    private var translationBinding: Binding<String> {
        return Binding(
            get: { preferences.preferredTranslation },
            set: { preferences.setPreferredTranslation($0) }
        )
    }

    private var themeBinding: Binding<ThemeMode> {
        return Binding(
            get: { preferences.theme },
            set: { preferences.setTheme($0) }
        )
    }

    /// "" means "follow the device language"; otherwise one of the 11 language codes.
    private var languageBinding: Binding<String> {
        return Binding(
            get: { preferences.languageSelection },
            set: { preferences.applyLanguageSelection($0) }
        )
    }

    private func link(_ page: LegalPage) -> URL? {
        return LegalLinks.url(for: page, languageCode: preferences.languageCode, base: frontendURL)
    }

    private var appVersion: String {
        return Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? ""
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker(L10n.languageSection, selection: languageBinding) {
                        Text(L10n.languageDevice).tag("")
                        ForEach(LanguageSupport.supportedCodes, id: \.self) { code in
                            Text(verbatim: LanguageSupport.nativeName(for: code)).tag(code)
                        }
                    }
                } header: {
                    Text(L10n.languageSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
                Section {
                    Picker(L10n.translationSection, selection: translationBinding) {
                        Text(L10n.translationDefault).tag("")
                        if !preferences.preferredTranslation.isEmpty
                            && !model.translations.contains(where: { $0.code == preferences.preferredTranslation }) {
                            // The saved choice is not in the (filtered or not yet loaded) list.
                            Text(preferences.preferredTranslation).tag(preferences.preferredTranslation)
                        }
                        ForEach(model.translations) { translation in
                            Text(translation.name).tag(translation.code)
                        }
                    }
                    if model.isLoading {
                        ProgressView()
                    }
                    if model.loadFailed {
                        Text(L10n.translationsLoadFailed)
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                } header: {
                    Text(L10n.translationSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
                Section {
                    Picker(L10n.themeSection, selection: themeBinding) {
                        ForEach(ThemeMode.allCases) { mode in
                            Text(mode.title).tag(mode)
                        }
                    }
                    .pickerStyle(.segmented)
                } header: {
                    Text(L10n.themeSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
                Section {
                    if let url = link(.privacy) {
                        Link(L10n.privacy, destination: url)
                    }
                    if let url = link(.terms) {
                        Link(L10n.terms, destination: url)
                    }
                    if let url = link(.about) {
                        Link(L10n.aboutLink, destination: url)
                    }
                    LabeledContent(L10n.version, value: appVersion)
                } header: {
                    Text(L10n.aboutSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
            }
            .vqList()
            .navigationTitle(L10n.settingsTitle)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.done) { dismiss() }
                }
            }
            .task { await model.load() }
        }
        .vqScreen()
    }
}
