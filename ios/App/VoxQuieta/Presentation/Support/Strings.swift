import Foundation

/// Every user-facing string, in one place, as `String(localized:defaultValue:)` with English
/// defaults. `Resources/Localizable.xcstrings` carries the same keys (English only until the
/// localization slice generates the other 10 languages from the Android / web sources).
enum L10n {
    // Chat
    static var appName: String { String(localized: "app.name", defaultValue: "Vox Quieta") }
    static var chatPlaceholder: String { String(localized: "chat.placeholder", defaultValue: "Ask a question about the Bible") }
    static var send: String { String(localized: "chat.send", defaultValue: "Send") }
    static var stop: String { String(localized: "chat.stop", defaultValue: "Stop") }
    static var newChat: String { String(localized: "chat.newChat", defaultValue: "New chat") }
    static var history: String { String(localized: "chat.history", defaultValue: "Conversations") }
    static var settings: String { String(localized: "chat.settings", defaultValue: "Settings") }
    static var welcomeTitle: String { String(localized: "chat.welcome.title", defaultValue: "Welcome") }
    static var welcomeBody: String { String(localized: "chat.welcome.body", defaultValue: "Ask anything about the Bible and get an answer grounded in Scripture.") }
    static var thinking: String { String(localized: "chat.thinking", defaultValue: "Thinking") }
    static var responseStopped: String { String(localized: "chat.responseStopped", defaultValue: "Response stopped") }
    static var youSaid: String { String(localized: "chat.a11y.you", defaultValue: "You") }
    static var assistantSaid: String { String(localized: "chat.a11y.assistant", defaultValue: "Vox Quieta") }
    static var verseLinkHint: String { String(localized: "chat.a11y.verseHint", defaultValue: "Opens the verse") }
    static var breakTitle: String { String(localized: "chat.break.title", defaultValue: "Time for a break") }
    static var newSession: String { String(localized: "chat.break.newSession", defaultValue: "New session") }

    static func sessionLimit(_ limit: Int) -> String {
        let format = String(
            localized: "chat.sessionLimit",
            defaultValue: "You've had %lld messages in this session! Why not take a break and enjoy God's creation outside? \u{1F333}"
        )
        return String(format: format, Int64(limit))
    }

    // Offline
    static var offlineBanner: String { String(localized: "offline.banner", defaultValue: "You are offline. Saved conversations can still be read.") }

    // Errors
    static var errorNotConfigured: String { String(localized: "error.notConfigured", defaultValue: "This build is not configured to reach the server.") }
    static var errorOffline: String { String(localized: "error.offline", defaultValue: "No connection. Check your network and try again.") }
    static var errorVerification: String { String(localized: "error.verification", defaultValue: "Verification failed. Please try again in a moment.") }
    static var errorRateLimited: String { String(localized: "error.rateLimited", defaultValue: "Too many requests. Please wait a moment and try again.") }
    static var errorServer: String { String(localized: "error.server", defaultValue: "The server had a problem. Please try again.") }
    static var errorGeneric: String { String(localized: "error.generic", defaultValue: "Something went wrong. Please try again.") }

    // Verse sheet
    static var verseLoading: String { String(localized: "verse.loading", defaultValue: "Loading verse") }
    static var verseFailed: String { String(localized: "verse.failed", defaultValue: "The verse could not be loaded.") }
    static var verseRetry: String { String(localized: "verse.retry", defaultValue: "Try again") }
    static var done: String { String(localized: "common.done", defaultValue: "Done") }

    // Conversations
    static var conversationsTitle: String { String(localized: "conversations.title", defaultValue: "Conversations") }
    static var conversationsEmpty: String { String(localized: "conversations.empty", defaultValue: "No saved conversations yet.") }
    static var delete: String { String(localized: "common.delete", defaultValue: "Delete") }

    // Settings
    static var settingsTitle: String { String(localized: "settings.title", defaultValue: "Settings") }
    static var translationSection: String { String(localized: "settings.translation", defaultValue: "Bible translation") }
    static var translationDefault: String { String(localized: "settings.translation.default", defaultValue: "Default for my language") }
    static var translationsLoadFailed: String { String(localized: "settings.translation.loadFailed", defaultValue: "Translations could not be loaded.") }
    static var themeSection: String { String(localized: "settings.theme", defaultValue: "Appearance") }
    static var themeSystem: String { String(localized: "settings.theme.system", defaultValue: "System") }
    static var themeLight: String { String(localized: "settings.theme.light", defaultValue: "Light") }
    static var themeDark: String { String(localized: "settings.theme.dark", defaultValue: "Dark") }
    static var aboutSection: String { String(localized: "settings.about", defaultValue: "About") }
    static var privacy: String { String(localized: "settings.privacy", defaultValue: "Privacy Policy") }
    static var terms: String { String(localized: "settings.terms", defaultValue: "Terms of Service") }
    static var aboutLink: String { String(localized: "settings.aboutLink", defaultValue: "About Vox Quieta") }
    static var version: String { String(localized: "settings.version", defaultValue: "Version") }

    // Configuration error
    static var configErrorTitle: String { String(localized: "config.error.title", defaultValue: "App not configured") }
    static var configErrorBody: String { String(localized: "config.error.body", defaultValue: "This build is missing required settings, so it cannot reach the server. Set them in ios/Config and rebuild.") }
    static func configErrorMissing(_ names: String) -> String {
        let format = String(localized: "config.error.missing", defaultValue: "Missing: %@")
        return String(format: format, names)
    }
}
