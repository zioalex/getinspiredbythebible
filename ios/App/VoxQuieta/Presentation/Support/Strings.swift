import Foundation

/// Every user-facing string, in one place, with an English default. `Resources/Localizable.xcstrings`
/// is generated from this file by `scripts/generate_ios_strings.py` (11 languages); never edit the
/// catalog by hand. Strings resolve through `LocalizedBundle`, so the language picked in Settings
/// applies at runtime and an unknown key or language falls back to English.
enum L10n {
    private static func tr(localized key: String, defaultValue: String) -> String {
        return LocalizedBundle.shared.string(forKey: key, defaultValue: defaultValue)
    }

    // Chat
    static var appName: String { tr(localized: "app.name", defaultValue: "Vox Quieta") }
    static var chatPlaceholder: String { tr(localized: "chat.placeholder", defaultValue: "Share what's on your heart…") }
    static var send: String { tr(localized: "chat.send", defaultValue: "Send") }
    static var stop: String { tr(localized: "chat.stop", defaultValue: "Stop") }
    static var newChat: String { tr(localized: "chat.newChat", defaultValue: "New chat") }
    static var history: String { tr(localized: "chat.history", defaultValue: "Conversations") }
    static var settings: String { tr(localized: "chat.settings", defaultValue: "Settings") }
    static var welcomeTitle: String { tr(localized: "chat.welcome.title", defaultValue: "Get inspired daily by God's Word") }
    static var welcomeBody: String { tr(localized: "chat.welcome.body", defaultValue: "Bring your burdens to God's Word. Scripture speaks comfort, strength, and hope into every season of life.") }
    static var responseStopped: String { tr(localized: "chat.responseStopped", defaultValue: "This response was interrupted") }
    static var youSaid: String { tr(localized: "chat.a11y.you", defaultValue: "You") }
    static var assistantSaid: String { tr(localized: "chat.a11y.assistant", defaultValue: "Vox Quieta") }
    static var newSession: String { tr(localized: "chat.break.newSession", defaultValue: "Start New Session") }

    static func sessionLimit(_ limit: Int) -> String {
        let template = tr(
            localized: "chat.sessionLimit",
            defaultValue: "You've had %lld messages in this session! Why not take a break and enjoy God's creation outside? \u{1F333}"
        )
        return String(format: template, limit)
    }

    // Offline
    static var offlineBanner: String { tr(localized: "offline.banner", defaultValue: "You're offline. You can read past messages, but sending new ones requires an internet connection.") }

    // Errors
    static var errorOffline: String { tr(localized: "error.offline", defaultValue: "Network error. Please check your connection.") }
    static var errorVerification: String { tr(localized: "error.verification", defaultValue: "We couldn't verify your device. Please wait a moment and try again.") }
    static var errorServer: String { tr(localized: "error.server", defaultValue: "Server error. Please try again later.") }
    static var errorGeneric: String { tr(localized: "error.generic", defaultValue: "Something went wrong. Please try again.") }

    // Verse sheet
    static var verseFailed: String { tr(localized: "verse.failed", defaultValue: "Something went wrong. Please try again.") }
    static var verseRetry: String { tr(localized: "verse.retry", defaultValue: "Retry") }
    static var done: String { tr(localized: "common.done", defaultValue: "Done") }

    // Conversations
    static var conversationsTitle: String { tr(localized: "conversations.title", defaultValue: "Conversations") }
    static var conversationsEmpty: String { tr(localized: "conversations.empty", defaultValue: "Start your first conversation") }
    static var delete: String { tr(localized: "common.delete", defaultValue: "Delete conversation") }

    // Settings
    static var settingsTitle: String { tr(localized: "settings.title", defaultValue: "Settings") }
    static var translationSection: String { tr(localized: "settings.translation", defaultValue: "Bible Version") }
    static var translationDefault: String { tr(localized: "settings.translation.default", defaultValue: "Auto") }
    static var translationsLoadFailed: String { tr(localized: "settings.translation.loadFailed", defaultValue: "Something went wrong. Please try again.") }
    static var themeSection: String { tr(localized: "settings.theme", defaultValue: "Theme") }
    static var themeSystem: String { tr(localized: "settings.theme.system", defaultValue: "System default") }
    static var themeLight: String { tr(localized: "settings.theme.light", defaultValue: "Light") }
    static var themeDark: String { tr(localized: "settings.theme.dark", defaultValue: "Dark") }
    static var aboutSection: String { tr(localized: "settings.about", defaultValue: "About") }
    static var privacy: String { tr(localized: "settings.privacy", defaultValue: "Privacy Policy") }
    static var terms: String { tr(localized: "settings.terms", defaultValue: "Terms of Service") }
    static var aboutLink: String { tr(localized: "settings.aboutLink", defaultValue: "About Vox Quieta") }
    static var languageSection: String { tr(localized: "settings.language", defaultValue: "Language") }
    static var languageDevice: String { tr(localized: "settings.language.device", defaultValue: "System default") }
    static var version: String { tr(localized: "settings.version", defaultValue: "Version") }
}
