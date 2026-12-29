import SwiftUI
import UIKit

/// Language, translation and theme pickers plus the Privacy / Terms / About links. No donate entry.
@MainActor
struct SettingsView: View {
    @State private var model: SettingsViewModel
    let preferences: AppPreferences
    let frontendURL: URL?
    /// A choice in the language picker ("" follows the device); the chat screen applies it.
    let onSelectLanguage: (String) -> Void
    /// Replays the first-launch tour (Android "Show app tour again"); nil hides the row.
    let onShowTour: (() -> Void)?
    /// Church search and the contact form (BITB-439); nil hides those rows (no network client).
    let supportAPI: (any SupportAPI)?
    /// Opens the church finder through the chat's own path (`ChatViewModel.openChurchFinder`), as
    /// Android's drawer item does; nil hides the row.
    let onFindChurch: (() -> Void)?
    let diagnostics: DiagnosticLog
    @State private var sheet: SupportSheet?
    @Environment(\.dismiss) private var dismiss

    /// The sheets Settings opens itself (the church finder opens from the chat screen) (BITB-439).
    private enum SupportSheet: String, Identifiable {
        case contact
        case diagnostic

        var id: String { rawValue }
    }

    init(
        model: SettingsViewModel,
        preferences: AppPreferences,
        frontendURL: URL?,
        onSelectLanguage: @escaping (String) -> Void,
        onShowTour: (() -> Void)? = nil,
        supportAPI: (any SupportAPI)? = nil,
        onFindChurch: (() -> Void)? = nil,
        diagnostics: DiagnosticLog = DiagnosticLog.shared
    ) {
        _model = State(initialValue: model)
        self.preferences = preferences
        self.frontendURL = frontendURL
        self.onSelectLanguage = onSelectLanguage
        self.onShowTour = onShowTour
        self.supportAPI = supportAPI
        self.onFindChurch = onFindChurch
        self.diagnostics = diagnostics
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

    private var aiProcessingBinding: Binding<Bool> {
        return Binding(
            get: { preferences.aiProcessingAllowed },
            set: { preferences.setAIProcessingAllowed($0) }
        )
    }

    /// "" means "follow the device language"; otherwise one of the 11 language codes.
    var languageBinding: Binding<String> {
        return Binding(
            get: { preferences.languageSelection },
            set: { onSelectLanguage($0) }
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
                        ForEach(TranslationChoices.options(saved: preferences.preferredTranslation, translations: model.translations), id: \.code) { choice in
                            Text(choice.name ?? L10n.translationDefault).tag(choice.code)
                        }
                    }
                    if model.isLoading {
                        ProgressView()
                    }
                    if model.loadFailed {
                        Text(L10n.translationsLoadFailed)
                            .font(.footnote)
                            .foregroundStyle(Theme.onSurfaceVariant)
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
                    Toggle(L10n.aiSettingsToggle, isOn: aiProcessingBinding)
                } header: {
                    Text(L10n.aiSettingsSection).foregroundStyle(Theme.primary)
                } footer: {
                    Text(L10n.aiSettingsFooter).foregroundStyle(Theme.onSurfaceVariant)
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
                    if let onShowTour = onShowTour {
                        Button(L10n.showTourAgain) { onShowTour() }
                    }
                    LabeledContent(L10n.version, value: appVersion)
                } header: {
                    Text(L10n.aboutSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
                Section {
                    if let onFindChurch = onFindChurch {
                        Button(L10n.churchEntry) { onFindChurch() }
                            .frame(minHeight: 44)
                    }
                    if supportAPI != nil {
                        Button(L10n.diagnosticOpen) { sheet = .diagnostic }
                            .frame(minHeight: 44)
                    }
                } header: {
                    Text(L10n.supportSection).foregroundStyle(Theme.primary)
                }
                .listRowBackground(Theme.surface)
                if supportAPI != nil {
                    Section {
                        Button(L10n.contactOpen) { sheet = .contact }
                            .frame(minHeight: 44)
                    } header: {
                        Text(L10n.contactSection).foregroundStyle(Theme.primary)
                    }
                    .listRowBackground(Theme.surface)
                }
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
        .sheet(item: $sheet) { which in
            supportSheet(which)
        }
    }

    @ViewBuilder
    private func supportSheet(_ which: SupportSheet) -> some View {
        switch which {
        case .contact:
            if let api = supportAPI {
                ContactFormSheet(model: ContactViewModel(api: api, diagnostics: diagnostics))
            }
        case .diagnostic:
            if let api = supportAPI {
                DiagnosticReportSheet(
                    model: DiagnosticReportViewModel(
                        api: api,
                        info: DiagnosticDeviceInfo.current(languageCode: preferences.languageCode),
                        log: diagnostics,
                        copyToClipboard: { UIPasteboard.general.string = $0 }
                    )
                )
            }
        }
    }
}
