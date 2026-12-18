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

    // Feedback (BITB-429 P2): Android feedback_* and action_feedback_* wording
    static var feedbackHelpful: String { tr(localized: "feedback.helpful", defaultValue: "This was helpful") }
    static var feedbackNotHelpful: String { tr(localized: "feedback.notHelpful", defaultValue: "This was not helpful") }
    static var feedbackThanks: String { tr(localized: "feedback.thanks", defaultValue: "Thanks for your feedback!") }
    static var feedbackUndo: String { tr(localized: "feedback.undo", defaultValue: "Undo") }
    static var feedbackCommentHint: String { tr(localized: "feedback.commentHint", defaultValue: "Tell us more (optional)") }
    static var feedbackSend: String { tr(localized: "feedback.send", defaultValue: "Send") }
    static var feedbackSending: String { tr(localized: "feedback.sending", defaultValue: "Sending feedback…") }
    static var feedbackMaintainerNotice: String { tr(localized: "feedback.maintainerNotice", defaultValue: "Your message will be shared with the app's maintainer.") }
    static var feedbackReasonPrompt: String { tr(localized: "feedback.reasonPrompt", defaultValue: "What went wrong?") }
    static var feedbackReasonInaccurate: String { tr(localized: "feedback.reason.inaccurate", defaultValue: "Inaccurate") }
    static var feedbackReasonUnhelpful: String { tr(localized: "feedback.reason.unhelpful", defaultValue: "Unhelpful") }
    static var feedbackReasonWrongVerse: String { tr(localized: "feedback.reason.wrongVerse", defaultValue: "Wrong verse") }
    static var feedbackReasonTone: String { tr(localized: "feedback.reason.tone", defaultValue: "Tone") }
    static var feedbackReasonOther: String { tr(localized: "feedback.reason.other", defaultValue: "Other") }
    static var feedbackFailed: String { tr(localized: "feedback.failed", defaultValue: "Something went wrong. Please try again.") }
    static var feedbackRetry: String { tr(localized: "feedback.retry", defaultValue: "Retry") }

    // Crisis card (BITB-429 P2): Android crisis_* wording
    static var crisisHeading: String { tr(localized: "crisis.heading", defaultValue: "You don't have to face this alone — talk to someone now") }
    static var crisisEmergencyLabel: String { tr(localized: "crisis.emergencyLabel", defaultValue: "Emergency number") }
    static var crisisCall: String { tr(localized: "crisis.call", defaultValue: "Call") }
    static var crisisText: String { tr(localized: "crisis.text", defaultValue: "Text") }
    static var crisisInternational: String { tr(localized: "crisis.international", defaultValue: "More helplines worldwide") }
    static var crisisChooseCountry: String { tr(localized: "crisis.chooseCountry", defaultValue: "Choose your country") }
    static var crisisCancel: String { tr(localized: "crisis.cancel", defaultValue: "Cancel") }

    static func crisisEmergencyAria(_ number: String) -> String {
        return String(format: tr(localized: "crisis.emergencyAria", defaultValue: "Call emergency number %@"), number)
    }

    static func crisisNotInCountry(_ country: String) -> String {
        return String(format: tr(localized: "crisis.notInCountry", defaultValue: "Not in %@?"), country)
    }

    static func crisisCallLineAria(_ name: String) -> String {
        return String(format: tr(localized: "crisis.callLineAria", defaultValue: "Call %@"), name)
    }

    static func crisisTextLineAria(_ name: String) -> String {
        return String(format: tr(localized: "crisis.textLineAria", defaultValue: "Text %@"), name)
    }

    static func crisisRegionSaved(_ country: String) -> String {
        return String(format: tr(localized: "crisis.regionSaved", defaultValue: "We'll use %@ numbers from your next message."), country)
    }

    static func crisisLocalEmergencyHint(_ number: String) -> String {
        return String(format: tr(localized: "crisis.localEmergencyHint", defaultValue: "Call your local emergency number (%@ works from most mobile phones)."), number)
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
    // Chapter reader and verses panel (BITB-429 P3): Android verse sheet / verses panel wording
    static var verseReadChapter: String { tr(localized: "verse.readChapter", defaultValue: "Read full chapter") }
    static var versesOpen: String { tr(localized: "verses.open", defaultValue: "Related verses") }
    static var versesTitle: String { tr(localized: "verses.title", defaultValue: "Related Verses") }
    static var versesFilterCited: String { tr(localized: "verses.filter.cited", defaultValue: "Cited") }
    static var versesEmpty: String { tr(localized: "verses.empty", defaultValue: "No verses found for this filter.") }

    static func versesFilterAllRelated(_ count: Int) -> String {
        return String(format: tr(localized: "verses.filter.allRelated", defaultValue: "All Related (%lld)"), count)
    }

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
