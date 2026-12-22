import SwiftUI

/// Chooses between the configuration error screen and the chat, and applies the theme and the UI language (locale, layout direction, rebuild on change).
@MainActor
struct RootView: View {
    let environment: AppEnvironment

    var body: some View {
        let languageCode = environment.preferences.languageCode
        Group {
            if environment.config.isValid {
                ChatScreen(environment: environment)
            } else {
                ConfigErrorView(missing: environment.config.missingSettings)
            }
        }
        .tint(Theme.primary)
        .preferredColorScheme(environment.preferences.theme.colorScheme)
        .environment(\.locale, Locale(identifier: languageCode))
        .environment(\.layoutDirection, LanguageSupport.isRightToLeft(languageCode) ? .rightToLeft : .leftToRight)
        // A new identity rebuilds the whole tree, so every `L10n` string re-resolves after a switch.
        .id(languageCode)
    }
}
