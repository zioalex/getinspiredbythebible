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
    static var continueConversation: String { tr(localized: "chat.break.continue", defaultValue: "Continue this conversation") }

    static func sessionLimit(_ limit: Int) -> String {
        let template = tr(
            localized: "chat.sessionLimit",
            defaultValue: "You've had %lld messages in this session! Why not take a break and enjoy God's creation outside? \u{1F333}"
        )
        return String(format: template, limit)
    }

    // Message action rail (BITB-455): Android action_listen, action_copy_message, share_prefix ... wording
    static var messageListen: String { tr(localized: "message.listen", defaultValue: "Listen to this answer") }
    static var messagePauseListening: String { tr(localized: "message.pauseListening", defaultValue: "Pause reading") }
    static var messageResumeListening: String { tr(localized: "message.resumeListening", defaultValue: "Resume reading") }
    static var messageStateListening: String { tr(localized: "message.state.listening", defaultValue: "Reading aloud") }
    static var messageStatePaused: String { tr(localized: "message.state.paused", defaultValue: "Reading paused") }
    static var messageStateIdle: String { tr(localized: "message.state.idle", defaultValue: "Not reading aloud") }
    static var messageCopy: String { tr(localized: "message.copy", defaultValue: "Copy message") }
    static var messageShare: String { tr(localized: "message.share", defaultValue: "Share message") }
    static var messageCopied: String { tr(localized: "message.copied", defaultValue: "Copied") }
    static var messageSharePrefix: String { tr(localized: "message.sharePrefix", defaultValue: "I found this inspiring biblical insight:") }

    // Follow-up chips and language-switch banner (BITB-438): Android wording
    static var followUpsLabel: String { tr(localized: "chat.followUps.label", defaultValue: "Suggested follow-up questions") }
    static var languageSwitchSwitch: String { tr(localized: "chat.languageSwitch.switch", defaultValue: "Switch") }
    static var languageSwitchDismiss: String { tr(localized: "chat.languageSwitch.dismiss", defaultValue: "Dismiss language suggestion") }

    static func languageSwitchText(_ languageName: String) -> String {
        return String(
            format: tr(localized: "chat.languageSwitch.text", defaultValue: "It looks like you're typing in %@. Switch the app language?"),
            languageName
        )
    }

    // Starter-question chips on the welcome screen (BITB-437): Android prompt_suggestion_1..100, same wording.
    private static let starterPromptEntries: [(localized: String, defaultValue: String)] = [
        (localized: "chat.prompt.1", defaultValue: "I'm struggling and need God's comfort"),
        (localized: "chat.prompt.2", defaultValue: "Help me find the strength to forgive"),
        (localized: "chat.prompt.3", defaultValue: "I need encouragement and hope today"),
        (localized: "chat.prompt.4", defaultValue: "What does Scripture say about healing a broken heart?"),
        (localized: "chat.prompt.5", defaultValue: "I feel anxious and can't stop worrying"),
        (localized: "chat.prompt.6", defaultValue: "What does the Bible say about fear?"),
        (localized: "chat.prompt.7", defaultValue: "I'm going through deep grief right now"),
        (localized: "chat.prompt.8", defaultValue: "Help me trust God when life is hard"),
        (localized: "chat.prompt.9", defaultValue: "I feel completely alone and lost"),
        (localized: "chat.prompt.10", defaultValue: "What does God say about my worth?"),
        (localized: "chat.prompt.11", defaultValue: "I'm struggling with anger and bitterness"),
        (localized: "chat.prompt.12", defaultValue: "Verses about finding peace in chaos"),
        (localized: "chat.prompt.13", defaultValue: "I need strength to keep going"),
        (localized: "chat.prompt.14", defaultValue: "What does the Bible say about hope?"),
        (localized: "chat.prompt.15", defaultValue: "Help me understand God's purpose for my life"),
        (localized: "chat.prompt.16", defaultValue: "I'm facing a really hard decision"),
        (localized: "chat.prompt.17", defaultValue: "What does Scripture say about marriage?"),
        (localized: "chat.prompt.18", defaultValue: "I feel like God isn't listening to my prayers"),
        (localized: "chat.prompt.19", defaultValue: "How do I forgive someone who hurt me deeply?"),
        (localized: "chat.prompt.20", defaultValue: "I'm dealing with depression and darkness"),
        (localized: "chat.prompt.21", defaultValue: "What does the Bible say about anxiety?"),
        (localized: "chat.prompt.22", defaultValue: "I need wisdom for a difficult situation"),
        (localized: "chat.prompt.23", defaultValue: "Help me find joy when I feel empty"),
        (localized: "chat.prompt.24", defaultValue: "What does God say about loneliness?"),
        (localized: "chat.prompt.25", defaultValue: "I'm struggling with doubt about my faith"),
        (localized: "chat.prompt.26", defaultValue: "Verses about courage when I'm afraid"),
        (localized: "chat.prompt.27", defaultValue: "What does the Bible say about patience?"),
        (localized: "chat.prompt.28", defaultValue: "I'm grieving the loss of someone I love"),
        (localized: "chat.prompt.29", defaultValue: "Help me love others the way God loves me"),
        (localized: "chat.prompt.30", defaultValue: "What does Scripture say about temptation?"),
        (localized: "chat.prompt.31", defaultValue: "I feel like I've failed God too many times"),
        (localized: "chat.prompt.32", defaultValue: "Verses about God's grace and mercy"),
        (localized: "chat.prompt.33", defaultValue: "What does the Bible say about forgiveness?"),
        (localized: "chat.prompt.34", defaultValue: "I need help being a better parent"),
        (localized: "chat.prompt.35", defaultValue: "How do I find peace in a broken world?"),
        (localized: "chat.prompt.36", defaultValue: "What does God say about work and purpose?"),
        (localized: "chat.prompt.37", defaultValue: "I'm struggling with feelings of shame"),
        (localized: "chat.prompt.38", defaultValue: "Verses about trusting God's plan"),
        (localized: "chat.prompt.39", defaultValue: "What does the Bible say about healing?"),
        (localized: "chat.prompt.40", defaultValue: "I need guidance in my relationships"),
        (localized: "chat.prompt.41", defaultValue: "How do I grow closer to God each day?"),
        (localized: "chat.prompt.42", defaultValue: "What does Scripture say about gratitude?"),
        (localized: "chat.prompt.43", defaultValue: "I'm facing persecution for my beliefs"),
        (localized: "chat.prompt.44", defaultValue: "Help me understand what prayer really is"),
        (localized: "chat.prompt.45", defaultValue: "What does the Bible say about death?"),
        (localized: "chat.prompt.46", defaultValue: "I'm struggling with envy and comparison"),
        (localized: "chat.prompt.47", defaultValue: "Verses about God's faithfulness"),
        (localized: "chat.prompt.48", defaultValue: "What does Scripture say about eternal life?"),
        (localized: "chat.prompt.49", defaultValue: "I feel unworthy of God's love"),
        (localized: "chat.prompt.50", defaultValue: "How do I deal with a difficult person?"),
        (localized: "chat.prompt.51", defaultValue: "What does the Bible say about money?"),
        (localized: "chat.prompt.52", defaultValue: "I need help controlling my tongue"),
        (localized: "chat.prompt.53", defaultValue: "Verses about God's promises to me"),
        (localized: "chat.prompt.54", defaultValue: "What does Scripture say about creation?"),
        (localized: "chat.prompt.55", defaultValue: "I'm struggling with pride in my life"),
        (localized: "chat.prompt.56", defaultValue: "How do I handle conflict in my family?"),
        (localized: "chat.prompt.57", defaultValue: "What does the Bible say about identity in Christ?"),
        (localized: "chat.prompt.58", defaultValue: "I need courage to step out in faith"),
        (localized: "chat.prompt.59", defaultValue: "Help me find meaning in my suffering"),
        (localized: "chat.prompt.60", defaultValue: "What does God say about worship?"),
        (localized: "chat.prompt.61", defaultValue: "I'm dealing with financial stress and fear"),
        (localized: "chat.prompt.62", defaultValue: "Verses about the power of prayer"),
        (localized: "chat.prompt.63", defaultValue: "What does the Bible say about wisdom?"),
        (localized: "chat.prompt.64", defaultValue: "I feel distant from God lately"),
        (localized: "chat.prompt.65", defaultValue: "How do I resist temptation every day?"),
        (localized: "chat.prompt.66", defaultValue: "What does Scripture say about justice?"),
        (localized: "chat.prompt.67", defaultValue: "I'm struggling to believe God is good"),
        (localized: "chat.prompt.68", defaultValue: "Verses about walking by faith"),
        (localized: "chat.prompt.69", defaultValue: "What does the Bible say about friendship?"),
        (localized: "chat.prompt.70", defaultValue: "I need help forgiving myself"),
        (localized: "chat.prompt.71", defaultValue: "How do I find rest when I'm exhausted?"),
        (localized: "chat.prompt.72", defaultValue: "What does God say about spiritual growth?"),
        (localized: "chat.prompt.73", defaultValue: "I'm afraid of what the future holds"),
        (localized: "chat.prompt.74", defaultValue: "Verses about God's love for me"),
        (localized: "chat.prompt.75", defaultValue: "What does the Bible say about humility?"),
        (localized: "chat.prompt.76", defaultValue: "I feel overwhelmed by everything"),
        (localized: "chat.prompt.77", defaultValue: "How do I deal with disappointment?"),
        (localized: "chat.prompt.78", defaultValue: "What does Scripture say about renewal?"),
        (localized: "chat.prompt.79", defaultValue: "I'm struggling with addiction and weakness"),
        (localized: "chat.prompt.80", defaultValue: "Verses about strength in weakness"),
        (localized: "chat.prompt.81", defaultValue: "What does the Bible say about compassion?"),
        (localized: "chat.prompt.82", defaultValue: "I feel hopeless about my situation"),
        (localized: "chat.prompt.83", defaultValue: "How do I trust God with my children?"),
        (localized: "chat.prompt.84", defaultValue: "What does Scripture say about the Holy Spirit?"),
        (localized: "chat.prompt.85", defaultValue: "I need help staying faithful to God"),
        (localized: "chat.prompt.86", defaultValue: "Verses about new beginnings and fresh starts"),
        (localized: "chat.prompt.87", defaultValue: "What does the Bible say about sacrifice?"),
        (localized: "chat.prompt.88", defaultValue: "I'm questioning whether God really cares"),
        (localized: "chat.prompt.89", defaultValue: "Help me pray when I don't know what to say"),
        (localized: "chat.prompt.90", defaultValue: "What does Scripture say about perseverance?"),
        (localized: "chat.prompt.91", defaultValue: "I'm struggling with loneliness in my marriage"),
        (localized: "chat.prompt.92", defaultValue: "Verses about God's presence with me"),
        (localized: "chat.prompt.93", defaultValue: "What does the Bible say about serving others?"),
        (localized: "chat.prompt.94", defaultValue: "I need peace about a situation I can't control"),
        (localized: "chat.prompt.95", defaultValue: "How do I raise my kids in faith?"),
        (localized: "chat.prompt.96", defaultValue: "What does Scripture say about redemption?"),
        (localized: "chat.prompt.97", defaultValue: "I feel stuck and don't know my next step"),
        (localized: "chat.prompt.98", defaultValue: "Verses about light overcoming darkness"),
        (localized: "chat.prompt.99", defaultValue: "What does the Bible say about generosity?"),
        (localized: "chat.prompt.100", defaultValue: "I need to be reminded that God is with me"),
    ]

    /// All 100 starter prompts in the UI language, in Android's order.
    static var starterPrompts: [String] {
        return starterPromptEntries.map { tr(localized: $0.localized, defaultValue: $0.defaultValue) }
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

    // First-launch overlays (BITB-444): Android about_intro_*, whats_new_*, tour_* wording
    static var aboutIntroTitle: String { tr(localized: "about.intro.title", defaultValue: "Why Vox Quieta") }
    static var aboutIntroBody: String {
        tr(
            localized: "about.intro.body",
            defaultValue: "Depression and mental health struggles affect so many people. Vox Quieta was built to be simple, accessible, and deeply rooted in Scripture \u{2014} a gentle companion for moments of struggle, not a replacement for therapy or pastoral care."
        )
    }
    static var aboutIntroReadMore: String { tr(localized: "about.intro.readMore", defaultValue: "Read more") }
    static var aboutIntroContinue: String { tr(localized: "about.intro.continue", defaultValue: "Continue") }
    static var whatsNewTitle: String { tr(localized: "whatsNew.title", defaultValue: "What's New") }
    static var whatsNewDismiss: String { tr(localized: "whatsNew.dismiss", defaultValue: "Got it") }
    static var whatsNewSeeAll: String { tr(localized: "whatsNew.seeAll", defaultValue: "See all") }
    static var tourNext: String { tr(localized: "tour.next", defaultValue: "Next") }
    static var tourSkip: String { tr(localized: "tour.skip", defaultValue: "Skip") }
    static var tourStep1Title: String { tr(localized: "tour.step1.title", defaultValue: "Your menu") }
    static var tourStep1Body: String { tr(localized: "tour.step1.body", defaultValue: "Your chat history, settings & new chats live here.") }
    static var tourStep2Title: String { tr(localized: "tour.step2.title", defaultValue: "Bible version") }
    static var tourStep2Body: String { tr(localized: "tour.step2.body", defaultValue: "Switch Bible versions.") }
    static var tourStep3Title: String { tr(localized: "tour.step3.title", defaultValue: "Language") }
    static var tourStep3Body: String { tr(localized: "tour.step3.body", defaultValue: "Change the app language.") }
    static var tourStep4Title: String { tr(localized: "tour.step4.title", defaultValue: "Ask anything") }
    static var tourStep4Body: String { tr(localized: "tour.step4.body", defaultValue: "Start a conversation.") }
    static var showTourAgain: String { tr(localized: "settings.showTour", defaultValue: "Show app tour again") }

    static func tourStepIndicator(_ step: Int, of total: Int) -> String {
        return String(format: tr(localized: "tour.stepIndicator", defaultValue: "Step %lld of %lld"), step, total)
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

    // Church finder (BITB-439): Android church_finder_* wording; the typed city goes to the server as is
    static var churchBannerText: String { tr(localized: "church.banner.text", defaultValue: "Looking for a faith community?") }
    static var churchFind: String { tr(localized: "church.find", defaultValue: "Find a Church") }
    static var churchDismiss: String { tr(localized: "church.dismiss", defaultValue: "Dismiss") }
    static var churchClose: String { tr(localized: "church.close", defaultValue: "Close church finder") }
    static var churchSearchPlaceholder: String { tr(localized: "church.search.placeholder", defaultValue: "City in English (e.g., Rome, Munich, Zurich)") }
    static var churchSearchButton: String { tr(localized: "church.search.button", defaultValue: "Search") }
    static var churchSearchHint: String { tr(localized: "church.search.hint", defaultValue: "Use English city names (e.g., Rome, Munich, Vienna)") }
    static var churchLocationRequired: String { tr(localized: "church.search.required", defaultValue: "Please enter a city or location") }
    static var churchEnterLocation: String { tr(localized: "church.search.enter", defaultValue: "Enter a location to search") }
    static var churchNoneFound: String { tr(localized: "church.none", defaultValue: "No churches found") }
    static var churchNoneHint: String { tr(localized: "church.noneHint", defaultValue: "Try a different location or broader search term.") }
    static var churchWebsite: String { tr(localized: "church.website", defaultValue: "Website") }
    static var churchEmail: String { tr(localized: "church.email", defaultValue: "Email") }
    static var churchEntry: String { tr(localized: "church.entry", defaultValue: "Search a community") }

    // Contact form and the Support / Contact settings sections (BITB-439): Android contact_* wording
    static var supportSection: String { tr(localized: "settings.support", defaultValue: "Support") }
    static var contactSection: String { tr(localized: "contact.section", defaultValue: "Contact") }
    static var contactOpen: String { tr(localized: "contact.open", defaultValue: "Get in Touch") }
    static var contactSubtitle: String { tr(localized: "contact.subtitle", defaultValue: "Share your thoughts or report an issue") }
    static var contactSubjectLabel: String { tr(localized: "contact.subject.label", defaultValue: "Subject") }
    static var contactSubjectSpiritual: String { tr(localized: "contact.subject.spiritual", defaultValue: "Spiritual / Biblical question") }
    static var contactSubjectFeedback: String { tr(localized: "contact.subject.feedback", defaultValue: "General Feedback") }
    static var contactSubjectBug: String { tr(localized: "contact.subject.bug", defaultValue: "Bug Report") }
    static var contactSubjectFeature: String { tr(localized: "contact.subject.feature", defaultValue: "Feature Request") }
    static var contactSubjectOther: String { tr(localized: "contact.subject.other", defaultValue: "Other") }
    static var contactEmailLabel: String { tr(localized: "contact.email.label", defaultValue: "Your email (for our reply)") }
    static var contactEmailPlaceholder: String { tr(localized: "contact.email.placeholder", defaultValue: "you@example.com") }
    static var contactEmailRequired: String { tr(localized: "contact.email.required", defaultValue: "Please enter your email so we can reply") }
    static var contactEmailInvalid: String { tr(localized: "contact.email.invalid", defaultValue: "Please enter a valid email address") }
    static var contactMessageLabel: String { tr(localized: "contact.message.label", defaultValue: "Message") }
    static var contactMessagePlaceholder: String { tr(localized: "contact.message.placeholder", defaultValue: "Share your thoughts, report an issue, or suggest an improvement…") }
    static var contactMessageRequired: String { tr(localized: "contact.message.required", defaultValue: "Please enter a message") }
    static var contactBugStepsLabel: String { tr(localized: "contact.bug.steps.label", defaultValue: "Steps to reproduce") }
    static var contactBugStepsPlaceholder: String { tr(localized: "contact.bug.steps.placeholder", defaultValue: "e.g. 1. Open the app, 2. Tap a verse, 3. ...") }
    static var contactBugExpectedLabel: String { tr(localized: "contact.bug.expected.label", defaultValue: "Expected vs. actual behavior") }
    static var contactBugExpectedPlaceholder: String { tr(localized: "contact.bug.expected.placeholder", defaultValue: "e.g. Expected the verse to open, but the app froze") }
    static var contactPrivacyNote: String { tr(localized: "contact.privacyNote", defaultValue: "Your message and email address will be kept for 90 days, only to answer you.") }
    static var contactSend: String { tr(localized: "contact.send", defaultValue: "Send Message") }
    static var contactSuccessTitle: String { tr(localized: "contact.success.title", defaultValue: "Message sent successfully!") }
    static var contactSuccessDescription: String { tr(localized: "contact.success.description", defaultValue: "Thank you for reaching out. We'll review your message soon.") }
    static var errorContactEmailInvalid: String { tr(localized: "error.contact.emailInvalid", defaultValue: "Please enter a valid email so we can reply.") }

    // Diagnostic report (BITB-439): Android's bug-report wording; only the preview sections and Copy are iOS wording
    static var diagnosticNote: String { tr(localized: "diagnostic.note", defaultValue: "A debug log (no personal data) and basic device info will be included.") }
    static var diagnosticOpen: String { tr(localized: "diagnostic.open", defaultValue: "Send Diagnostic Report") }
    static var diagnosticDoingLabel: String { tr(localized: "diagnostic.doing.label", defaultValue: "What were you doing?") }
    static var diagnosticDoingPlaceholder: String { tr(localized: "diagnostic.doing.placeholder", defaultValue: "e.g. I tapped a verse chip and the screen went blank") }
    static var diagnosticExpectedLabel: String { tr(localized: "diagnostic.expected.label", defaultValue: "What did you expect to happen?") }
    static var diagnosticExpectedPlaceholder: String { tr(localized: "diagnostic.expected.placeholder", defaultValue: "e.g. The verse text should have opened in a bottom sheet") }
    static var diagnosticSend: String { tr(localized: "diagnostic.send", defaultValue: "Send report with log") }
    static var diagnosticSuccessTitle: String { tr(localized: "diagnostic.success.title", defaultValue: "Bug report sent") }
    static var diagnosticSuccessDescription: String { tr(localized: "diagnostic.success.description", defaultValue: "Thanks — we received your report and will review it soon.") }
    static var diagnosticTitle: String { tr(localized: "diagnostic.title", defaultValue: "Send a bug report") }
    static var diagnosticSubtitle: String { tr(localized: "diagnostic.subtitle", defaultValue: "Help us fix what went wrong. Your answers and the app log will be included in the report we send.") }
    static var diagnosticDeviceSection: String { tr(localized: "diagnostic.deviceSection", defaultValue: "Device and app") }
    static var diagnosticLogSection: String { tr(localized: "diagnostic.logSection", defaultValue: "Recent app log") }
    static var diagnosticLogEmpty: String { tr(localized: "diagnostic.logEmpty", defaultValue: "No log entries yet.") }
    static var diagnosticShare: String { tr(localized: "diagnostic.share", defaultValue: "Or save the log to this device") }
    static var diagnosticCopy: String { tr(localized: "diagnostic.copy", defaultValue: "Copy") }
    static var diagnosticCopied: String { tr(localized: "diagnostic.copied", defaultValue: "Copied to the clipboard") }

    // iPad layout (BITB-428): pane labels, the reader pane's empty state and chapter buttons, the sidebar toggle
    static var chatPane: String { tr(localized: "chat.pane", defaultValue: "Chat") }
    static var readerPane: String { tr(localized: "reader.pane", defaultValue: "Chapter reader") }
    static var readerEmptyTitle: String { tr(localized: "reader.empty.title", defaultValue: "Read Scripture here") }
    static var readerEmptyBody: String { tr(localized: "reader.empty.body", defaultValue: "Tap a Bible reference in an answer to open its chapter beside the conversation.") }
    static var readerPreviousChapter: String { tr(localized: "reader.previousChapter", defaultValue: "Previous chapter") }
    static var readerNextChapter: String { tr(localized: "reader.nextChapter", defaultValue: "Next chapter") }
    static var sidebarShow: String { tr(localized: "sidebar.show", defaultValue: "Show conversations") }
    static var sidebarHide: String { tr(localized: "sidebar.hide", defaultValue: "Hide conversations") }

    // AI permission (BITB-531): the sheet before the first message and its Settings switch
    static var aiConsentTitle: String { tr(localized: "aiConsent.title", defaultValue: "Before your message is sent") }
    static var aiConsentBody: String { tr(localized: "aiConsent.body", defaultValue: "To answer you, Vox Quieta sends your message and the recent messages in this chat to our server, which shares them with these AI services:") }
    static var aiConsentOpenRouter: String { tr(localized: "aiConsent.openRouter", defaultValue: "OpenRouter: writes the answer and checks messages for safety") }
    static var aiConsentAzure: String { tr(localized: "aiConsent.azure", defaultValue: "Microsoft Azure: finds matching Bible passages and, as a backup, checks messages for safety") }
    static var aiConsentOpenAI: String { tr(localized: "aiConsent.openAI", defaultValue: "OpenAI: as a backup, checks messages for safety") }
    static var aiConsentChoice: String { tr(localized: "aiConsent.choice", defaultValue: "Your message is only sent if you allow it. You can change this at any time in Settings.") }
    static var aiConsentAllow: String { tr(localized: "aiConsent.allow", defaultValue: "Allow and send") }
    static var aiConsentNotNow: String { tr(localized: "aiConsent.notNow", defaultValue: "Not now") }
    static var aiSettingsSection: String { tr(localized: "settings.ai.section", defaultValue: "AI processing") }
    static var aiSettingsToggle: String { tr(localized: "settings.ai.toggle", defaultValue: "Share my messages with AI services") }
    static var aiSettingsFooter: String { tr(localized: "settings.ai.footer", defaultValue: "Your message and the recent messages in the chat are shared with OpenRouter, Microsoft Azure and OpenAI to find Bible passages, write answers and check messages for safety. If you turn this off, you will not get new answers; saved conversations stay readable.") }
}
