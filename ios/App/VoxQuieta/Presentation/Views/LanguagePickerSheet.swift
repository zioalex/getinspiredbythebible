import SwiftUI

extension AppPreferences {
    /// "" means "follow the device language"; otherwise one of the 11 language codes. This is the
    /// value the Settings picker and the header's language sheet both select.
    var languageSelection: String {
        return usesDeviceLanguage ? "" : languageCode
    }

    /// Applies a picker choice exactly as Settings does: empty follows the device, a code switches
    /// the UI language (unsupported codes are ignored by `setLanguageCode`).
    func applyLanguageSelection(_ value: String) {
        if value.isEmpty {
            useDeviceLanguage()
        } else {
            setLanguageCode(value)
        }
    }
}

/// The globe button's compact language list: the device default plus the 11 languages, each in
/// its own script. A pick is handed to `onSelect` (the same path as the Settings picker, which
/// starts a new chat when the language changes) and closes the sheet.
@MainActor
struct LanguagePickerSheet: View {
    let preferences: AppPreferences
    let onSelect: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                row(title: L10n.languageDevice, value: "")
                ForEach(LanguageSupport.supportedCodes, id: \.self) { code in
                    row(title: LanguageSupport.nativeName(for: code), value: code)
                }
            }
            .vqList()
            .navigationTitle(L10n.languageSection)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.done) { dismiss() }
                }
            }
        }
        .vqScreen()
        .presentationDetents([.medium, .large])
    }

    /// What tapping a row does, apart from closing the sheet; tests call it directly.
    func choose(_ value: String) {
        onSelect(value)
    }

    private func row(title: String, value: String) -> some View {
        let selected = preferences.languageSelection == value
        return Button {
            choose(value)
            dismiss()
        } label: {
            HStack {
                Text(verbatim: title)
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
