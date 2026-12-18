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
    static var chatPlaceholder: String { tr(localized: "chat.placeholder", defaultValue: "Ask a question about the Bible") }
    static var send: String { tr(localized: "chat.send", defaultValue: "Send") }
    static var stop: String { tr(localized: "chat.stop", defaultValue: "Stop") }
    static var newChat: String { tr(localized: "chat.newChat", defaultValue: "New chat") }
    static var history: String { tr(localized: "chat.history", defaultValue: "Conversations") }
    static var settings: String { tr(localized: "chat.settings", defaultValue: "Settings") }
    static var welcomeTitle: String { tr(localized: "chat.welcome.title", defaultValue: "Welcome") }
    static var welcomeBody: String { tr(localized: "chat.welcome.body", defaultValue: "Ask anything about the Bible and get an answer grounded in Scripture.") }
    static var thinking: String { tr(localized: "chat.thinking", defaultValue: "Thinking") }
    static var responseStopped: String { tr(localized: "chat.responseStopped", defaultValue: "Response stopped") }
    static var youSaid: String { tr(localized: "chat.a11y.you", defaultValue: "You") }
    static var assistantSaid: String { tr(localized: "chat.a11y.assistant", defaultValue: "Vox Quieta") }
    static var verseLinkHint: String { tr(localized: "chat.a11y.verseHint", defaultValue: "Opens the verse") }
    static var breakTitle: String { tr(localized: "chat.break.title", defaultValue: "Time for a break") }
    static var newSession: String { tr(localized: "chat.break.newSession", defaultValue: "New session") }

    static func sessionLimit(_ limit: Int) -> String {
        let template = tr(
            localized: "chat.sessionLimit",
            defaultValue: "You've had %lld messages in this session! Why not take a break and enjoy God's creation outside? \u{1F333}"
        )
        return String(format: template, limit)
    }

    // Offline
    static var offlineBanner: String { tr(localized: "offline.banner", defaultValue: "You are offline. Saved conversations can still be read.") }

    // Errors
    static var errorNotConfigured: String { tr(localized: "error.notConfigured", defaultValue: "This build is not configured to reach the server.") }
    static var errorOffline: String { tr(localized: "error.offline", defaultValue: "No connection. Check your network and try again.") }
    static var errorVerification: String { tr(localized: "error.verification", defaultValue: "Verification failed. Please try again in a moment.") }
    static var errorRateLimited: String { tr(localized: "error.rateLimited", defaultValue: "Too many requests. Please wait a moment and try again.") }
    static var errorServer: String { tr(localized: "error.server", defaultValue: "The server had a problem. Please try again.") }
    static var errorGeneric: String { tr(localized: "error.generic", defaultValue: "Something went wrong. Please try again.") }

    // Verse sheet
    static var verseLoading: String { tr(localized: "verse.loading", defaultValue: "Loading verse") }
    static var verseFailed: String { tr(localized: "verse.failed", defaultValue: "The verse could not be loaded.") }
    static var verseRetry: String { tr(localized: "verse.retry", defaultValue: "Try again") }
    static var done: String { tr(localized: "common.done", defaultValue: "Done") }

    // Conversations
    static var conversationsTitle: String { tr(localized: "conversations.title", defaultValue: "Conversations") }
    static var conversationsEmpty: String { tr(localized: "conversations.empty", defaultValue: "No saved conversations yet.") }
    static var delete: String { tr(localized: "common.delete", defaultValue: "Delete") }

    // Settings
    static var settingsTitle: String { tr(localized: "settings.title", defaultValue: "Settings") }
    static var translationSection: String { tr(localized: "settings.translation", defaultValue: "Bible translation") }
    static var translationDefault: String { tr(localized: "settings.translation.default", defaultValue: "Default for my language") }
    static var translationsLoadFailed: String { tr(localized: "settings.translation.loadFailed", defaultValue: "Translations could not be loaded.") }
    static var themeSection: String { tr(localized: "settings.theme", defaultValue: "Appearance") }
    static var themeSystem: String { tr(localized: "settings.theme.system", defaultValue: "System") }
    static var themeLight: String { tr(localized: "settings.theme.light", defaultValue: "Light") }
    static var themeDark: String { tr(localized: "settings.theme.dark", defaultValue: "Dark") }
    static var aboutSection: String { tr(localized: "settings.about", defaultValue: "About") }
    static var privacy: String { tr(localized: "settings.privacy", defaultValue: "Privacy Policy") }
    static var terms: String { tr(localized: "settings.terms", defaultValue: "Terms of Service") }
    static var aboutLink: String { tr(localized: "settings.aboutLink", defaultValue: "About Vox Quieta") }
    static var languageSection: String { tr(localized: "settings.language", defaultValue: "Language") }
    static var languageDevice: String { tr(localized: "settings.language.device", defaultValue: "Device language") }
    static var version: String { tr(localized: "settings.version", defaultValue: "Version") }

    // Configuration error
    static var configErrorTitle: String { tr(localized: "config.error.title", defaultValue: "App not configured") }
    static var configErrorBody: String { tr(localized: "config.error.body", defaultValue: "This build is missing required settings, so it cannot reach the server. Set them in ios/Config and rebuild.") }
    static func configErrorMissing(_ names: String) -> String {
        let template = tr(localized: "config.error.missing", defaultValue: "Missing: %@")
        return String(format: template, names)
    }
}
