import SwiftUI

/// The header's Bible-version button (Android's `drawer_change_bible_version` icon): a compact
/// list of the same translations Settings offers, writing the same preference.
@MainActor
struct TranslationPickerSheet: View {
    @State private var model: SettingsViewModel
    let preferences: AppPreferences
    @Environment(\.dismiss) private var dismiss

    init(model: SettingsViewModel, preferences: AppPreferences) {
        _model = State(initialValue: model)
        self.preferences = preferences
    }

    var body: some View {
        NavigationStack {
            List {
                ForEach(TranslationChoices.options(saved: preferences.preferredTranslation, translations: model.translations), id: \.code) { choice in
                    row(choice)
                }
                if model.isLoading {
                    ProgressView()
                        .listRowBackground(Theme.surface)
                }
                if model.loadFailed {
                    Text(L10n.translationsLoadFailed)
                        .font(.footnote)
                        .foregroundStyle(Theme.onSurfaceVariant)
                        .listRowBackground(Theme.surface)
                }
            }
            .vqList()
            .navigationTitle(L10n.translationSection)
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
        .presentationDetents([.medium, .large])
    }

    private func row(_ choice: TranslationChoices.Choice) -> some View {
        let selected = preferences.preferredTranslation == choice.code
        return Button {
            preferences.setPreferredTranslation(choice.code)
            dismiss()
        } label: {
            HStack {
                Text(verbatim: choice.name ?? L10n.translationDefault)
                Spacer(minLength: 8)
                if selected {
                    Image(systemName: "checkmark")
                        .foregroundStyle(Theme.primary)
                        .accessibilityHidden(true)
                }
            }
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .listRowBackground(Theme.surface)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}
