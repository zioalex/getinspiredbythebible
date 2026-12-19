import Foundation

enum DiagnosticLevel: String, Sendable {
    case info = "I"
    case warning = "W"
    case error = "E"
}

enum DiagnosticCategory: String, Sendable {
    case app
    case chat
    case church
    case contact
    case network
    case turnstile
}

/// Keeps private data out of the diagnostic log. The log is meant for fixed event names and codes
/// (`church.search failed: URLError -1009`); this is the safety net for anything else that is
/// passed in. No regular expressions: the text is split into words and each word is judged.
enum DiagnosticRedactor {
    static let maxMessageLength = 160
    /// A word this long is more likely a token or identifier than something worth reading.
    static let longestPlainWord = 24

    static func sanitize(_ text: String) -> String {
        // Control characters (newlines, tabs) become spaces, so one event is always one line.
        var flattened = String.UnicodeScalarView()
        for scalar in text.unicodeScalars {
            if CharacterSet.controlCharacters.contains(scalar) || CharacterSet.newlines.contains(scalar) {
                flattened.append(" ")
            } else {
                flattened.append(scalar)
            }
        }
        let words = String(flattened).split(separator: " ", omittingEmptySubsequences: true).map { String($0) }
        var cleaned: [String] = []
        var redactNext = false
        for word in words {
            if redactNext {
                // "token: abc": the value is the next word.
                cleaned.append("[redacted]")
                redactNext = false
                continue
            }
            // "Bearer abc" and "key = abc": the word after a standalone marker is the secret.
            if word.lowercased() == "bearer" || word == "=" {
                cleaned.append(word)
                redactNext = true
                continue
            }
            if isSensitiveKeyOnly(word) {
                cleaned.append(word)
                redactNext = true
                continue
            }
            cleaned.append(redactWord(word))
        }
        let joined = cleaned.joined(separator: " ")
        if joined.count <= maxMessageLength { return joined }
        return String(joined.prefix(maxMessageLength))
    }

    /// Words that name a secret or a person's data; a value after them is never kept.
    private static let sensitiveKeys = ["token", "key", "secret", "password", "email", "authorization", "bearer", "apikey"]

    /// Top-level domains that mark a bare hostname such as "example.org" (no scheme needed).
    private static let hostSuffixes: Set<String> = [
        "com", "org", "net", "io", "app", "dev", "info", "edu", "gov", "co", "me", "ai", "ch", "de", "it",
        "fr", "es", "pt", "uk", "us", "ru", "cn", "in", "jp", "kr", "br", "eu", "xyz", "cloud", "online",
        "site", "test", "local", "internal",
    ]

    private static func isSensitive(_ key: String) -> Bool {
        let lower = key.lowercased()
        return sensitiveKeys.contains(where: { lower.contains($0) })
    }

    /// "token:" or "Authorization:" on its own: the next word is the value.
    private static func isSensitiveKeyOnly(_ word: String) -> Bool {
        guard word.hasSuffix(":"), word.count > 1 else { return false }
        return isSensitive(String(word.dropLast()))
    }

    private static func looksLikeHostname(_ word: String) -> Bool {
        var trimmedWord = word.trimmingCharacters(in: CharacterSet(charactersIn: ".,;:!?()[]\"'"))
        // "example.org:8080": the port does not change what it is.
        if let colon = trimmedWord.lastIndex(of: ":") {
            let port = trimmedWord[trimmedWord.index(after: colon)...]
            if !port.isEmpty, port.allSatisfy({ $0.isASCII && $0.isNumber }) {
                trimmedWord = String(trimmedWord[trimmedWord.startIndex..<colon])
            }
        }
        let labels = trimmedWord.split(separator: ".", omittingEmptySubsequences: false)
        guard labels.count >= 2, let last = labels.last else { return false }
        // A dotted quad such as "192.0.2.10" is an address, whatever the "suffix".
        if labels.count == 4, labels.allSatisfy({ !$0.isEmpty && $0.count <= 3 && $0.allSatisfy { $0.isASCII && $0.isNumber } }) {
            return true
        }
        guard hostSuffixes.contains(last.lowercased()) else { return false }
        return labels.allSatisfy { label in
            !label.isEmpty && label.allSatisfy { $0.isLetter || $0.isNumber || $0 == "-" }
        }
    }

    private static func redactWord(_ word: String) -> String {
        let lower = word.lowercased()
        if word.contains("@") { return "[email]" }
        if lower.contains("://") || lower.hasPrefix("www.") { return "[url]" }
        // key=value: keep the key, drop the value (token=..., key=..., password=...).
        if let equals = word.firstIndex(of: "=") {
            let key = word[word.startIndex..<equals]
            return String(key) + "=[redacted]"
        }
        // key:value for a sensitive-looking key.
        if let colon = word.firstIndex(of: ":"), colon != word.startIndex {
            let key = String(word[word.startIndex..<colon])
            if isSensitive(key) { return key + ":[redacted]" }
        }
        // Anything with a slash is a path or an address.
        if word.contains("/") { return "[redacted]" }
        if looksLikeHostname(word) { return "[host]" }
        if word.count >= longestPlainWord { return "[redacted]" }
        return word
    }
}

/// A small in-memory ring buffer of sanitized events, the iPhone counterpart of Android's
/// `LogCollector`. It lives only in memory (gone after the app quits, like Android) and never
/// leaves the phone unless the user shares a report. Callers pass fixed event names and codes,
/// never message text, tokens or anything the user typed; `DiagnosticRedactor` is the second line
/// of defence.
final class DiagnosticLog: @unchecked Sendable {
    static let shared = DiagnosticLog()
    static let defaultCapacity = 200

    private let capacity: Int
    private let clock: () -> Date
    private let lock = NSLock()
    private var entries: [String] = []

    init(capacity: Int = DiagnosticLog.defaultCapacity, clock: @escaping () -> Date = { Date() }) {
        self.capacity = max(1, capacity)
        self.clock = clock
    }

    func record(_ level: DiagnosticLevel, _ category: DiagnosticCategory, _ message: String) {
        let stamp = DiagnosticLog.timestamp(clock())
        let line = "\(stamp) \(level.rawValue)/\(category.rawValue): \(DiagnosticRedactor.sanitize(message))"
        lock.lock()
        defer { lock.unlock() }
        entries.append(line)
        if entries.count > capacity {
            entries.removeFirst(entries.count - capacity)
        }
    }

    /// Oldest first.
    var lines: [String] {
        lock.lock()
        defer { lock.unlock() }
        return entries
    }

    func clear() {
        lock.lock()
        defer { lock.unlock() }
        entries.removeAll()
    }

    private static func timestamp(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.string(from: date)
    }

    /// A short, content-free description of an error for the log: its kind and numeric code, never
    /// `localizedDescription` (which can carry an address).
    static func describe(_ error: Error) -> String {
        if let url = error as? URLError {
            return "URLError \(url.code.rawValue)"
        }
        if let api = error as? APIError {
            switch api {
            case .notConfigured:
                return "not configured"
            case .invalidURL:
                return "invalid URL"
            case .invalidResponse:
                return "invalid response"
            case .http(let status, _):
                return "http \(status)"
            }
        }
        return String(describing: type(of: error))
    }
}
