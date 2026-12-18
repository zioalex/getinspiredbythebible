import Foundation

/// Resolves `L10n` strings in the UI language chosen in Settings, not only the device language.
///
/// The compiled string catalog puts one `<code>.lproj` folder per language in the app bundle;
/// this type looks a key up in the selected language's folder first, then in English, then falls
/// back to the English default written in `Strings.swift`. One shared instance follows
/// `AppPreferences.languageCode` (set at launch by `AppEnvironment` and on every language change).
final class LocalizedBundle: @unchecked Sendable {
    static let shared = LocalizedBundle()

    private static let missingMarker = "\u{1}vq-missing\u{1}"

    private let root: Bundle
    private let lock = NSLock()
    private var selectedCode: String
    private var chain: [Bundle]

    init(root: Bundle = .main, languageCode: String = LanguageSupport.deviceLanguageCode()) {
        let code = LanguageSupport.supportedCode(forTag: languageCode) ?? LanguageSupport.fallbackCode
        self.root = root
        self.selectedCode = code
        self.chain = LocalizedBundle.makeChain(root: root, code: code)
    }

    /// The language strings currently resolve in (a supported code; unknown codes become English).
    var languageCode: String {
        lock.lock()
        defer { lock.unlock() }
        return selectedCode
    }

    /// Switches the language. An unsupported code selects English.
    func select(_ code: String) {
        let resolved = LanguageSupport.supportedCode(forTag: code) ?? LanguageSupport.fallbackCode
        let newChain = LocalizedBundle.makeChain(root: root, code: resolved)
        lock.lock()
        selectedCode = resolved
        chain = newChain
        lock.unlock()
    }

    /// The localized text for `key`, or `defaultValue` when no language has it.
    func string(forKey key: String, defaultValue: String) -> String {
        lock.lock()
        let bundles = chain
        lock.unlock()
        for bundle in bundles {
            let found = bundle.localizedString(forKey: key, value: LocalizedBundle.missingMarker, table: nil)
            if found != LocalizedBundle.missingMarker {
                return found
            }
        }
        return defaultValue
    }

    /// Selected language first, then English (when different). Languages with no folder are skipped.
    private static func makeChain(root: Bundle, code: String) -> [Bundle] {
        var codes = [code]
        if code != LanguageSupport.fallbackCode {
            codes.append(LanguageSupport.fallbackCode)
        }
        var bundles: [Bundle] = []
        for candidate in codes {
            if let path = root.path(forResource: candidate, ofType: "lproj"), let bundle = Bundle(path: path) {
                bundles.append(bundle)
            }
        }
        return bundles
    }
}
