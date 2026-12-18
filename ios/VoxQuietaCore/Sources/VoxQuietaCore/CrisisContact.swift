import Foundation

/// Phone, text and web targets for the crisis card (BITB-429 P2). Mirrors the helpers at the top
/// of Android `CrisisResourcesCard.kt`. Opening these URLs only shows the dialer, the messages
/// composer or the browser; the person still has to confirm, so no permission is involved.
public enum CrisisContact {
    /// Works from most mobile phones worldwide; the dial target when the local number is unknown.
    /// Same value as Android `FALLBACK_EMERGENCY_NUMBER`.
    public static let fallbackEmergencyNumber = "112"

    /// Characters Android's `dialableNumber` strips: whitespace (`[ \t\n\x0B\f\r]`), `-`, `.`,
    /// `(` and `)`. A leading `+` and the digits stay.
    /// Matched on unicode scalars, not Characters: "\r\n" is one Character in Swift but two
    /// whitespace characters to Java's `\s`.
    private static let stripped: Set<Unicode.Scalar> = [" ", "\t", "\n", "\u{0B}", "\u{0C}", "\r", "-", ".", "(", ")"]

    /// A display phone number reduced to what a `tel:` or `sms:` address may carry.
    public static func dialableNumber(_ raw: String) -> String {
        var kept = String.UnicodeScalarView()
        kept.append(contentsOf: raw.unicodeScalars.filter { !stripped.contains($0) })
        return String(kept)
    }

    /// `tel:` address for a display number, nil when nothing dialable is left.
    public static func telURL(_ number: String) -> URL? {
        return schemeURL("tel", number)
    }

    /// `sms:` address for a display number, nil when nothing dialable is left.
    public static func smsURL(_ number: String) -> URL? {
        return schemeURL("sms", number)
    }

    /// A web address from the server payload; only `http` and `https` are opened.
    public static func webURL(_ raw: String) -> URL? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: trimmed), let scheme = url.scheme?.lowercased() else { return nil }
        guard scheme == "https" || scheme == "http", url.host?.isEmpty == false else { return nil }
        return url
    }

    /// A web address as shown on the button: the scheme is dropped, like Android.
    public static func displayURL(_ raw: String) -> String {
        if raw.hasPrefix("https://") { return String(raw.dropFirst("https://".count)) }
        if raw.hasPrefix("http://") { return String(raw.dropFirst("http://".count)) }
        return raw
    }

    private static func schemeURL(_ scheme: String, _ number: String) -> URL? {
        let dialable = dialableNumber(number)
        guard !dialable.isEmpty else { return nil }
        // "+" is legal in a tel:/sms: address; anything else odd is percent-encoded.
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "+*#,;")
        guard let encoded = dialable.addingPercentEncoding(withAllowedCharacters: allowed) else { return nil }
        return URL(string: "\(scheme):\(encoded)")
    }
}
