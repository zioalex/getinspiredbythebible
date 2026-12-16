import Foundation
import SwiftUI

enum LegalPage: String {
    case privacy
    case terms
    case about
}

/// Locale-aware Privacy / Terms / About addresses on the public web app. Mirrors Android
/// `utils/LegalUrls.kt`; the base comes from the FRONTEND_URL build setting.
enum LegalLinks {
    static let supportedWebLocales: Set<String> = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

    static func webLocale(for languageCode: String) -> String {
        let lowered = languageCode.lowercased()
        let base = lowered.split(whereSeparator: { $0 == "-" || $0 == "_" }).first.map(String.init) ?? lowered
        return supportedWebLocales.contains(base) ? base : "en"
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
