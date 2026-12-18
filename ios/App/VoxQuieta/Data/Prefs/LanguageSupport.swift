import Foundation

/// The 11 UI languages the backend and the other clients support.
enum LanguageSupport {
    static let supportedCodes = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
    static let fallbackCode = "en"

    /// Maps a BCP-47 tag (`zh-Hant-TW`, `pt_BR`, `es-419`) to a supported code, or nil.
    static func supportedCode(forTag tag: String) -> String? {
        let lowered = tag.lowercased()
        let base = lowered.split(whereSeparator: { $0 == "-" || $0 == "_" }).first.map(String.init) ?? lowered
        return supportedCodes.contains(base) ? base : nil
    }

    /// First supported language in the user's preference order, else English.
    static func code(forPreferredLanguages languages: [String]) -> String {
        for tag in languages {
            if let code = supportedCode(forTag: tag) {
                return code
            }
        }
        return fallbackCode
    }

    static func deviceLanguageCode() -> String {
        return code(forPreferredLanguages: Locale.preferredLanguages)
    }
}
