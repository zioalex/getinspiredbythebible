import Foundation

/// The reference a citation span points at, copied from the server span.
public struct CitationReference: Equatable, Sendable {
    public var book: String
    public var chapter: Int
    public var verse: Int
    public var verseEnd: Int?
}

/// One piece of a rendered message.
public enum MessageSegment: Equatable, Sendable {
    case text(String)
    /// `range` is a range in the original message string.
    case citation(reference: CitationReference, text: String, range: Range<String.Index>)

    /// The visible text of this segment.
    public var displayText: String {
        switch self {
        case .text(let text):
            return text
        case .citation(_, let text, _):
            return text
        }
    }

    public var isCitation: Bool {
        switch self {
        case .text:
            return false
        case .citation:
            return true
        }
    }
}

/// Turns a message plus the server's `citations` spans into segments.
///
/// Each span is located by a literal substring search for its `text`, taking the match
/// numbered by its `occurrence`. The server's UTF-16 offsets are deliberately not used, so
/// emoji and other surrogate pairs earlier in the message cannot shift anything. Nothing here
/// interprets the message to find verse references: the server is the only source of them.
///
/// Anything unusable degrades to plain text without crashing or duplicating text: absent or
/// empty spans, text that is not found, an occurrence past the last match, and spans that
/// overlap an earlier one. Concatenating `displayText` of the result always equals the message.
public enum CitationRenderer {
    public static func segments(for message: String, citations: [CitationSpan]?) -> [MessageSegment] {
        if message.isEmpty { return [] }
        guard let citations = citations, !citations.isEmpty else {
            return [.text(message)]
        }

        var found: [(range: Range<String.Index>, span: CitationSpan)] = []
        for span in citations {
            if span.text.isEmpty || span.occurrence < 0 { continue }
            guard let range = locate(span.text, occurrence: span.occurrence, in: message) else { continue }
            found.append((range: range, span: span))
        }
        found.sort { first, second in
            if first.range.lowerBound != second.range.lowerBound {
                return first.range.lowerBound < second.range.lowerBound
            }
            return first.range.upperBound > second.range.upperBound
        }

        var result: [MessageSegment] = []
        var cursor = message.startIndex
        for item in found {
            // A span that starts before the end of the previous one overlaps it: drop it.
            if item.range.lowerBound < cursor { continue }
            if item.range.lowerBound > cursor {
                result.append(.text(String(message[cursor..<item.range.lowerBound])))
            }
            let reference = CitationReference(
                book: item.span.book,
                chapter: item.span.chapter,
                verse: item.span.verse,
                verseEnd: item.span.verseEnd
            )
            result.append(.citation(
                reference: reference,
                text: String(message[item.range]),
                range: item.range
            ))
            cursor = item.range.upperBound
        }
        if cursor < message.endIndex {
            result.append(.text(String(message[cursor..<message.endIndex])))
        }
        return result
    }

    /// Finds the `occurrence`-th literal match of `needle` in `message` (zero-based).
    /// The search advances one character at a time, like the web client's `indexOf` loop.
    static func locate(_ needle: String, occurrence: Int, in message: String) -> Range<String.Index>? {
        var searchStart = message.startIndex
        var seen = 0
        while searchStart < message.endIndex {
            guard let match = message.range(
                of: needle,
                options: .literal,
                range: searchStart..<message.endIndex
            ) else {
                return nil
            }
            if seen == occurrence { return match }
            seen += 1
            searchStart = message.index(after: match.lowerBound)
        }
        return nil
    }
}
