import Foundation
import SwiftUI

enum LegalPage: String {
    case privacy
    case terms
    case about
    /// The full release history on the web, what "See all" in What's New opens (BITB-444).
    case changelog
}

/// Locale-aware Privacy / Terms / About addresses on the public web app. Mirrors Android
/// `utils/LegalUrls.kt`; the base comes from the FRONTEND_URL build setting.
enum LegalLinks {
    static func webLocale(for languageCode: String) -> String {
        return LanguageSupport.supportedCode(forTag: languageCode) ?? LanguageSupport.fallbackCode
    }

    static func url(for page: LegalPage, languageCode: String, base: URL?) -> URL? {
        guard let base = base else { return nil }
        return base
            .appendingPathComponent(webLocale(for: languageCode))
            .appendingPathComponent(page.rawValue)
    }
}

extension ThemeMode {
    var colorScheme: ColorScheme? {
        switch self {
        case .system:
            return nil
        case .light:
            return .light
        case .dark:
            return .dark
        }
    }

    var title: String {
        switch self {
        case .system:
            return L10n.themeSystem
        case .light:
            return L10n.themeLight
        case .dark:
            return L10n.themeDark
        }
    }
}
