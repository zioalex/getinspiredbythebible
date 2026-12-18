import SwiftUI

/// Chooses between the configuration error screen and the chat, and applies the theme.
@MainActor
struct RootView: View {
    let environment: AppEnvironment

    var body: some View {
        Group {
            if environment.config.isValid {
                ChatScreen(environment: environment)
            } else {
                ConfigErrorView(missing: environment.config.missingSettings)
            }
        }
        .preferredColorScheme(environment.preferences.theme.colorScheme)
    }
}
