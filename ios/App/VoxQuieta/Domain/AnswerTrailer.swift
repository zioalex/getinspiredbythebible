import Foundation

/// BITB-320: removes a machine trailer the model wrote at the end of a reply
/// (`<!-- VERSES: ... -->`, `<!-- FOLLOWUPS: a|b -->`, including a half-received one) so it is
/// never shown. Used when `chat/finalize` failed and the server could not strip it for us.
/// Mirrors Android `stripAnswerTrailer` with plain substring searches (no regular expressions).
enum AnswerTrailer {
    static let commentOpen = "<!--"
    static let commentClose = "-->"
    static let trailerWords = ["verses", "followups"]

    static func strip(_ text: String) -> String {
        var result = text
        var searchStart = result.startIndex
        while searchStart < result.endIndex,
              let open = result.range(of: commentOpen, range: searchStart..<result.endIndex) {
            guard let close = result.range(of: commentClose, range: open.upperBound..<result.endIndex) else {
                // Unterminated comment: drop it and everything after it.
                result.removeSubrange(open.lowerBound..<result.endIndex)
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
        for dangling in ["<!-", "<!", "<"] where result.hasSuffix(dangling) {
            result.removeLast(dangling.count)
            break
        }
        while let last = result.last, last.isWhitespace {
            result.removeLast()
        }
        return result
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
