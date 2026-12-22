import Foundation

/// BITB-320: removes a machine trailer the model wrote at the end of a reply
/// (`<!-- VERSES: ... -->`, `<!-- FOLLOWUPS: a|b -->`, including a half-received one) so it is
/// never shown. Used when `chat/finalize` failed and the server could not strip it for us.
/// Mirrors Android `stripAnswerTrailer` with plain substring searches (no regular expressions).
enum AnswerTrailer {
    static let commentOpen = "<!--"
    static let commentClose = "-->"
    static let trailerWords = ["verses", "followups"]

    /// `trimDanglingOpener` removes a trailing `<`, `<!` or `<!-` (a comment opener still being
    /// received). Pass false for a finished answer, where that text is real content (BITB-446).
    static func strip(_ text: String, trimDanglingOpener: Bool = true) -> String {
        var result = text
        var searchStart = result.startIndex
        while searchStart < result.endIndex,
              let open = result.range(of: commentOpen, range: searchStart..<result.endIndex) {
            guard let close = result.range(of: commentClose, range: open.upperBound..<result.endIndex) else {
                // Unterminated comment: drop it (and everything after it) only while it can still
                // become a trailer; any other `<!--` text is real content and is kept as written.
                let tail = String(result[open.upperBound..<result.endIndex])
                if isPossibleTrailerStart(tail) {
                    result.removeSubrange(open.lowerBound..<result.endIndex)
                }
                break
            }
            let body = String(result[open.upperBound..<close.lowerBound])
            if isTrailerBody(body) {
                let offset = result.distance(from: result.startIndex, to: open.lowerBound)
                result.removeSubrange(open.lowerBound..<close.upperBound)
                searchStart = result.index(result.startIndex, offsetBy: offset)
            } else {
                searchStart = close.upperBound
            }
        }
        if trimDanglingOpener {
            for dangling in ["<!-", "<!", "<"] where result.hasSuffix(dangling) {
                result.removeLast(dangling.count)
                break
            }
        }
        while let last = result.last, last.isWhitespace {
            result.removeLast()
        }
        return result
    }

    /// True when the body of an unterminated comment is empty, a prefix of `verses` / `followups`,
    /// or already starts with one of them followed by optional whitespace and `:`.
    static func isPossibleTrailerStart(_ body: String) -> Bool {
        let lowered = String(body.lowercased().drop(while: { $0.isWhitespace }))
        if lowered.isEmpty { return true }
        for word in trailerWords {
            if word.hasPrefix(lowered) { return true }
            if lowered.hasPrefix(word) {
                let rest = lowered.dropFirst(word.count).drop(while: { $0.isWhitespace })
                if rest.isEmpty || rest.first == ":" { return true }
            }
        }
        return false
    }

    /// True for a comment body like ` VERSES: John 3:16 ` or `followups: a|b` (case-insensitive).
    static func isTrailerBody(_ body: String) -> Bool {
        let lowered = body.lowercased().drop(while: { $0.isWhitespace })
        for word in trailerWords where lowered.hasPrefix(word) {
            let rest = lowered.dropFirst(word.count).drop(while: { $0.isWhitespace })
            if rest.first == ":" {
                return true
            }
        }
        return false
    }
}
