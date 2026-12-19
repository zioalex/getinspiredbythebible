import Foundation

/// Follow-up question chips under the latest answer (BITB-438). Mirrors Android `shouldShowFollowUps`.
enum FollowUpChips {
    /// The rollout gate, true like Android's `CHAT_FOLLOW_UPS_ENABLED`. Set to false to switch the
    /// chips off in one place.
    static let followUpsEnabled = true

    /// Chips render only under the LATEST assistant message, while no reply is streaming, the session
    /// limit is not reached, and the server sent suggestions for the turn.
    static func shouldShow(
        index: Int,
        lastIndex: Int,
        role: ChatMessage.Role,
        isLoading: Bool,
        isSessionLimitReached: Bool,
        followUps: [String],
        enabled: Bool = FollowUpChips.followUpsEnabled
    ) -> Bool {
        return enabled
            && index == lastIndex
            && role == .assistant
            && !isLoading
            && !isSessionLimitReached
            && !followUps.isEmpty
    }
}

/// The "switch the app language?" suggestion the server sends when the user types in another
/// language (BITB-438). Mirrors Android `LanguageSwitchBanner` and its show rule.
enum LanguageSuggestion {
    /// The supported language code to offer, or nil for no banner: the suggestion must be non-blank,
    /// one of the 11 supported languages (an unknown code has no name to show) and different from
    /// the app's current language.
    static func visibleCode(suggestion: String?, currentLanguage: String) -> String? {
        guard let raw = suggestion else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { return nil }
        guard let code = LanguageSupport.supportedCode(forTag: trimmed) else { return nil }
        let current = LanguageSupport.supportedCode(forTag: currentLanguage) ?? currentLanguage
        return code == current ? nil : code
    }

    /// The suggested language written in itself, for the banner sentence.
    static func displayName(forCode code: String) -> String {
        return LanguageSupport.nativeName(for: code)
    }
}
