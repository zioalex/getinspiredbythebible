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
/// A span is located by the server's UTF-16 `start` / `end` offsets when the message holds
/// exactly its `text` there (BITB-422): the server does not count every copy of a reference
/// (code spans, links, comments), so only the offsets say which copy it meant. A span whose
/// offsets are missing or do not verify is located by a literal substring search for `text`,
/// taking the match numbered by its `occurrence`, like the web client. Nothing here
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

        // First every span whose offsets verify, so the text search below can avoid them.
        var found: [(range: Range<String.Index>, index: Int, span: CitationSpan)] = []
        var order: [(index: Int, span: CitationSpan)] = []
        for (index, span) in citations.enumerated() {
            if span.text.isEmpty { continue }
            if let range = verifiedRange(of: span, in: message) {
                found.append((range: range, index: index, span: span))
            } else if span.occurrence >= 0 {
                order.append((index: index, span: span))
            }
        }

        // The server counts `occurrence` among the spans it returns, and those never overlap.
        // So search for the longest text first (ties: earlier in the input) and let a match
        // that overlaps an already-resolved range count for nothing.
        order.sort { first, second in
            let firstLength = first.span.text.unicodeScalars.count
            let secondLength = second.span.text.unicodeScalars.count
            if firstLength != secondLength { return firstLength > secondLength }
            return first.index < second.index
        }

        for item in order {
            // Only spans with a different text shadow this one: same-text spans (occurrence 0,
            // 1, ...) are counted among themselves, exactly like the server does.
            let taken = found.filter { $0.span.text != item.span.text }.map { $0.range }
            guard let range = locate(
                item.span.text,
                occurrence: item.span.occurrence,
                in: message,
                excluding: taken
            ) else { continue }
            found.append((range: range, index: item.index, span: item.span))
        }
        // Same start: the longer range wins, then the earlier input.
        found.sort { first, second in
            if first.range.lowerBound != second.range.lowerBound {
                return first.range.lowerBound < second.range.lowerBound
            }
            if first.range.upperBound != second.range.upperBound {
                return first.range.upperBound > second.range.upperBound
            }
            return first.index < second.index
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

    /// The range at the span's UTF-16 offsets, or nil unless both are in bounds, neither
    /// splits a surrogate pair and the message holds exactly the span's `text` there.
    static func verifiedRange(of span: CitationSpan, in message: String) -> Range<String.Index>? {
        let units = message.utf16
        guard let start = span.start, let end = span.end,
              start >= 0, start < end, end <= units.count else {
            return nil
        }
        let lower = units.index(units.startIndex, offsetBy: start)
        let upper = units.index(lower, offsetBy: end - start)
        guard lower.samePosition(in: message.unicodeScalars) != nil,
              upper.samePosition(in: message.unicodeScalars) != nil,
              units[lower..<upper].elementsEqual(span.text.utf16) else {
            return nil
        }
        return lower..<upper
    }

    /// Finds the `occurrence`-th (zero-based) literal match of `needle` in `message`,
    /// ignoring matches that overlap any range in `excluding` (they are not counted).
    /// The search advances one character at a time, like the web client's `indexOf` loop.
    static func locate(
        _ needle: String,
        occurrence: Int,
        in message: String,
        excluding: [Range<String.Index>] = []
    ) -> Range<String.Index>? {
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
            let overlaps = excluding.contains { taken in
                return match.lowerBound < taken.upperBound && match.upperBound > taken.lowerBound
            }
            if !overlaps {
                if seen == occurrence { return match }
                seen += 1
            }
            searchStart = message.index(after: match.lowerBound)
        }
        return nil
    }
}
