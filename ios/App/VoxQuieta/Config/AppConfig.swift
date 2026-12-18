import Foundation

/// Build-time configuration read from Info.plist (values come from the xcconfig placeholders in
/// `ios/Config/`). Nothing here is a literal address or key: with empty placeholders the app shows
/// the configuration error screen instead of calling the network.
struct AppConfig: Equatable {
    static let apiBaseURLKey = "VQ_API_BASE_URL"
    static let turnstileSiteKeyKey = "VQ_TURNSTILE_SITE_KEY"
    static let frontendURLKey = "VQ_FRONTEND_URL"

    /// Names shown to the owner/developer when a required setting is missing (the xcconfig names).
    static let apiBaseURLSettingName = "API_BASE_URL"
    static let turnstileSiteKeySettingName = "TURNSTILE_SITE_KEY"

    let apiBaseURL: URL?
    let turnstileSiteKey: String?
    let frontendURL: URL?

    init(apiBaseURL: URL?, turnstileSiteKey: String?, frontendURL: URL?) {
        self.apiBaseURL = apiBaseURL
        self.turnstileSiteKey = turnstileSiteKey
        self.frontendURL = frontendURL
    }

    /// Parses an Info.plist dictionary. Empty values, unexpanded `$(NAME)` build variables and
    /// malformed values all count as "not configured".
    init(info: [String: Any]) {
        self.apiBaseURL = AppConfig.parseURL(info[AppConfig.apiBaseURLKey])
        self.turnstileSiteKey = AppConfig.parseSiteKey(info[AppConfig.turnstileSiteKeyKey])
        self.frontendURL = AppConfig.parseURL(info[AppConfig.frontendURLKey])
    }

    static func load(bundle: Bundle = .main) -> AppConfig {
        return AppConfig(info: bundle.infoDictionary ?? [:])
    }

    /// The build settings that are required but missing or invalid.
    var missingSettings: [String] {
        var missing: [String] = []
        if apiBaseURL == nil {
            missing.append(AppConfig.apiBaseURLSettingName)
        }
        if turnstileSiteKey == nil {
            missing.append(AppConfig.turnstileSiteKeySettingName)
        }
        return missing
    }

    var isValid: Bool {
        return missingSettings.isEmpty
    }

    /// Origin the Turnstile widget page is loaded under: the web app, else the API host.
    var turnstileBaseURL: URL? {
        return frontendURL ?? apiBaseURL
    }

    private static func clean(_ raw: Any?) -> String? {
        guard let text = raw as? String else { return nil }
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty || trimmed.hasPrefix("$(") { return nil }
        return trimmed
    }

    static func parseURL(_ raw: Any?) -> URL? {
        guard let text = clean(raw),
              let url = URL(string: text),
              let scheme = url.scheme?.lowercased(),
              scheme == "https" || scheme == "http",
              let host = url.host,
              !host.isEmpty
        else {
            return nil
        }
        return url
    }

    static func parseSiteKey(_ raw: Any?) -> String? {
        guard let text = clean(raw) else { return nil }
        // The key is interpolated into the widget page, so only plain key characters are allowed.
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-_"))
        for scalar in text.unicodeScalars where !allowed.contains(scalar) {
            return nil
        }
        return text
    }
}
