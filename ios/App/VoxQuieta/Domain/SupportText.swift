import Foundation

/// Text helpers shared by the church finder and the contact form. No regular expressions (the iOS
/// guard forbids them): every rule is written out with plain string operations.
enum SupportText {
    /// The backend counts code points, not grapheme clusters, so cut on unicode scalars.
    static func clip(_ text: String, _ limit: Int) -> String {
        if text.unicodeScalars.count <= limit { return text }
        var scalars = String.UnicodeScalarView()
        scalars.append(contentsOf: text.unicodeScalars.prefix(limit))
        return String(scalars)
    }

    static func trimmed(_ text: String) -> String {
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// nil for nil, empty or whitespace-only text; the trimmed text otherwise.
    static func nonBlank(_ text: String?) -> String? {
        guard let text = text else { return nil }
        let value = trimmed(text)
        return value.isEmpty ? nil : value
    }
}

/// Mirrors Android `EmailValidator.kt` (`^[^@\s]+@[^@\s]+\.[^@\s]+$` on the trimmed text): one `@`,
/// no whitespace, something before it, and a domain with a dot that has a character on both sides.
enum EmailValidator {
    static func isValid(_ value: String) -> Bool {
        let text = SupportText.trimmed(value)
        if text.isEmpty { return false }
        if text.unicodeScalars.contains(where: { CharacterSet.whitespacesAndNewlines.contains($0) }) {
            return false
        }
        let parts = text.split(separator: "@", maxSplits: 10, omittingEmptySubsequences: false)
        guard parts.count == 2 else { return false }
        let local = parts[0]
        let domain = Array(parts[1])
        if local.isEmpty || domain.count < 3 { return false }
        // A dot needs a character before it and after it, so it sits at index 1 ... count - 2.
        for index in 1..<(domain.count - 1) where domain[index] == "." {
            return true
        }
        return false
    }
}
