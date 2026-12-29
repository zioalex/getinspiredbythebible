import Foundation
import Observation

enum ThemeMode: String, CaseIterable, Identifiable {
    case system
    case light
    case dark

    var id: String { rawValue }
}

/// The slice of preferences the chat flow needs; lets view-model tests use a fake.
protocol ChatPreferences: AnyObject {
    /// Preferred Bible translation code for the UI language; empty means "server default".
    var preferredTranslation: String { get }
    var languageCode: String { get }
    /// BITB-531: true once the user allowed the current AI disclosure; without it no chat text is
    /// sent for AI processing (`chat/stream`, `chat/finalize`).
    var aiProcessingAllowed: Bool { get }
    func setAIProcessingAllowed(_ allowed: Bool)
    /// Messages allowed per session before the friendly "take a break" message (BITB-023).
    var sessionMaxRequests: Int { get }
    var interactionCount: Int { get }
    /// Applies the server's per-session limit; values below 1 are ignored.
    func setSessionMaxRequests(_ max: Int)
    /// BITB-471: when the last counted message is an hour or more old (or has no timestamp),
    /// starts a new session as `resetSession` does. Returns true when it did.
    @discardableResult
    func expireStaleSession() -> Bool
    /// Country the user picked in the crisis card ("Not in X?"); nil until they pick one. It is
    /// sent as `region` with `region_override` from the next message on (BITB-255).
    var crisisRegionOverride: String? { get }
    func setCrisisRegionOverride(_ code: String)
    func currentSessionId() -> String
    func setInteractionCount(_ count: Int)
    /// Starts a new session: fresh session id and the interaction count back to 0.
    @discardableResult
    func resetSession() -> String
}

/// UserDefaults-backed settings. Mirrors Android `data/preferences/` (Translation, Theme, Session).
@Observable
final class AppPreferences: ChatPreferences {
    /// Pre-config fallback, same as Android `ChatViewModel.MAX_INTERACTIONS`.
    static let defaultSessionMaxRequests = 10
    /// BITB-471: the server forgets a session after about an hour idle.
    static let sessionExpiry: TimeInterval = 60 * 60
    /// BITB-531: version of the AI disclosure the permission was given for. Raise it when a new
    /// recipient of chat text is added; everyone is then asked again.
    static let aiDisclosureVersion = 1

    enum Keys {
        static let theme = "theme_mode"
        static let sessionId = "session_id"
        /// Explicit UI-language choice (Settings picker); absent means "follow the device".
        static let language = "language_override"
        static let interactionCount = "interaction_count"
        /// When the last counted message was counted (seconds since 1970).
        static let lastInteractionAt = "interaction_count_updated_at"
        static let crisisRegionOverride = "crisis_region_override"
        static let aiDisclosureAccepted = "ai_disclosure_version_accepted"
        /// First-launch overlays (BITB-444); the same names as Android's `about_intro_seen`,
        /// `tour_seen` and `last_seen_version_code` (the notes version replaces the version code).
        static let aboutIntroSeen = "about_intro_seen"
        static let tourSeen = "tour_seen"
        static let lastSeenWhatsNewVersion = "last_seen_whats_new_version"
        static func translation(_ languageCode: String) -> String {
            return "preferred_translation_\(languageCode)"
        }
    }

    @ObservationIgnored private let defaults: UserDefaults
    @ObservationIgnored private let now: () -> Date
    private(set) var languageCode: String
    /// True while no explicit language is stored, so the UI follows the device language.
    private(set) var usesDeviceLanguage: Bool
    private(set) var sessionMaxRequests: Int
    private(set) var theme: ThemeMode
    private(set) var preferredTranslation: String
    private(set) var interactionCount: Int
    private(set) var crisisRegionOverride: String?
    /// 0 when permission was never given or was withdrawn.
    private(set) var acceptedAIDisclosureVersion: Int
    private(set) var aboutIntroSeen: Bool
    private(set) var tourSeen: Bool
    /// The notes version of the last What's New sheet shown (or recorded); nil until the first launch.
    private(set) var lastSeenWhatsNewVersion: String?

    init(
        defaults: UserDefaults = .standard,
        languageCode: String? = nil,
        sessionMaxRequests: Int = AppPreferences.defaultSessionMaxRequests,
        now: @escaping () -> Date = { Date() }
    ) {
        self.defaults = defaults
        self.now = now
        // An explicit argument wins, then a stored picker choice, then the device language.
        let stored = defaults.string(forKey: Keys.language).flatMap { LanguageSupport.supportedCode(forTag: $0) }
        let resolved = languageCode ?? stored ?? LanguageSupport.deviceLanguageCode()
        self.languageCode = resolved
        self.usesDeviceLanguage = languageCode == nil && stored == nil
        self.sessionMaxRequests = sessionMaxRequests
        self.theme = ThemeMode(rawValue: defaults.string(forKey: Keys.theme) ?? "") ?? .system
        self.preferredTranslation = defaults.string(forKey: Keys.translation(resolved)) ?? ""
        self.interactionCount = defaults.integer(forKey: Keys.interactionCount)
        self.crisisRegionOverride = defaults.string(forKey: Keys.crisisRegionOverride).flatMap { $0.isEmpty ? nil : $0 }
        self.acceptedAIDisclosureVersion = defaults.integer(forKey: Keys.aiDisclosureAccepted)
        self.aboutIntroSeen = defaults.bool(forKey: Keys.aboutIntroSeen)
        self.tourSeen = defaults.bool(forKey: Keys.tourSeen)
        self.lastSeenWhatsNewVersion = defaults.string(forKey: Keys.lastSeenWhatsNewVersion).flatMap { $0.isEmpty ? nil : $0 }
    }

    var aiProcessingAllowed: Bool {
        return AppPreferences.isDisclosureCurrent(
            accepted: acceptedAIDisclosureVersion,
            current: AppPreferences.aiDisclosureVersion
        )
    }

    /// Permission counts only for the disclosure version it was given for, or a newer one.
    static func isDisclosureCurrent(accepted: Int, current: Int) -> Bool {
        return accepted >= current
    }

    func setAIProcessingAllowed(_ allowed: Bool) {
        if allowed {
            acceptedAIDisclosureVersion = AppPreferences.aiDisclosureVersion
            defaults.set(AppPreferences.aiDisclosureVersion, forKey: Keys.aiDisclosureAccepted)
        } else {
            acceptedAIDisclosureVersion = 0
            defaults.removeObject(forKey: Keys.aiDisclosureAccepted)
        }
    }

    func markAboutIntroSeen() {
        aboutIntroSeen = true
        defaults.set(true, forKey: Keys.aboutIntroSeen)
    }

    func markTourSeen() {
        tourSeen = true
        defaults.set(true, forKey: Keys.tourSeen)
    }

    /// "Show app tour again" in Settings.
    func resetTourSeen() {
        tourSeen = false
        defaults.set(false, forKey: Keys.tourSeen)
    }

    func markWhatsNewSeen(version: String) {
        guard !version.isEmpty else { return }
        lastSeenWhatsNewVersion = version
        defaults.set(version, forKey: Keys.lastSeenWhatsNewVersion)
    }

    /// Switches the UI language (the Settings picker). Unsupported codes are ignored; the
    /// translation preference follows the language (it is stored per language). `L10n` resolves
    /// through `LocalizedBundle`, which is switched here so the next render uses the new language.
    func setLanguageCode(_ code: String) {
        guard let supported = LanguageSupport.supportedCode(forTag: code) else { return }
        LocalizedBundle.shared.select(supported)
        languageCode = supported
        usesDeviceLanguage = false
        defaults.set(supported, forKey: Keys.language)
        preferredTranslation = defaults.string(forKey: Keys.translation(supported)) ?? ""
    }

    /// Clears the explicit choice and follows the device language again.
    func useDeviceLanguage() {
        let device = LanguageSupport.deviceLanguageCode()
        defaults.removeObject(forKey: Keys.language)
        LocalizedBundle.shared.select(device)
        languageCode = device
        usesDeviceLanguage = true
        preferredTranslation = defaults.string(forKey: Keys.translation(device)) ?? ""
    }

    func setTheme(_ mode: ThemeMode) {
        theme = mode
        defaults.set(mode.rawValue, forKey: Keys.theme)
    }

    /// Pass an empty string to clear the preference.
    func setPreferredTranslation(_ code: String) {
        let trimmed = code.trimmingCharacters(in: .whitespacesAndNewlines)
        preferredTranslation = trimmed
        if trimmed.isEmpty {
            defaults.removeObject(forKey: Keys.translation(languageCode))
        } else {
            defaults.set(trimmed, forKey: Keys.translation(languageCode))
        }
    }

    /// Stores the country picked in the crisis card; stays on this device.
    func setCrisisRegionOverride(_ code: String) {
        let trimmed = code.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
        guard !trimmed.isEmpty else { return }
        crisisRegionOverride = trimmed
        defaults.set(trimmed, forKey: Keys.crisisRegionOverride)
    }

    func currentSessionId() -> String {
        if let existing = defaults.string(forKey: Keys.sessionId), !existing.isEmpty {
            return existing
        }
        let created = UUID().uuidString
        defaults.set(created, forKey: Keys.sessionId)
        return created
    }

    func setInteractionCount(_ count: Int) {
        let value = max(0, count)
        interactionCount = value
        defaults.set(value, forKey: Keys.interactionCount)
        if value > 0 {
            defaults.set(now().timeIntervalSince1970, forKey: Keys.lastInteractionAt)
        } else {
            defaults.removeObject(forKey: Keys.lastInteractionAt)
        }
    }

    func setSessionMaxRequests(_ max: Int) {
        guard max > 0, max != sessionMaxRequests else { return }
        sessionMaxRequests = max
    }

    @discardableResult
    func expireStaleSession() -> Bool {
        guard interactionCount > 0 else { return false }
        if let countedAt = defaults.object(forKey: Keys.lastInteractionAt) as? Double {
            // A negative age means the clock was moved back: expire too.
            let age = now().timeIntervalSince1970 - countedAt
            if age >= 0 && age < AppPreferences.sessionExpiry { return false }
        }
        resetSession()
        return true
    }

    @discardableResult
    func resetSession() -> String {
        let created = UUID().uuidString
        defaults.set(created, forKey: Keys.sessionId)
        setInteractionCount(0)
        return created
    }
}
