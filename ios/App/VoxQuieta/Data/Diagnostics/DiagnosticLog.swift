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
        let words = String(flattened).split(separator: " ", omittingEmptySubsequences: true)
        let cleaned = words.map { redactWord(String($0)) }
        let joined = cleaned.joined(separator: " ")
        if joined.count <= maxMessageLength { return joined }
        return String(joined.prefix(maxMessageLength))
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
