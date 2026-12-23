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
/// A span's `start` / `end` (UTF-16 offsets) are used first, when the message's code units at
/// those offsets are exactly the span `text`: that is the copy the server accepted, even when it
/// skipped an earlier copy (code span, markdown link, HTML comment, glued text). Spans whose
/// offsets are absent, corrupt or shifted fall back to a literal substring search for `text`,
/// taking the match numbered by `occurrence`. Nothing here interprets the message to find verse
/// references: the server is the only source of them.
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

        // Accepted ranges never overlap. In both passes resolve longest text first
        // (ties: earlier in the input).
        var order: [(index: Int, span: CitationSpan)] = []
        for (index, span) in citations.enumerated() {
            order.append((index: index, span: span))
        }
        order.sort { first, second in
            let firstLength = first.span.text.unicodeScalars.count
            let secondLength = second.span.text.unicodeScalars.count
            if firstLength != secondLength { return firstLength > secondLength }
            return first.index < second.index
        }

        // Pass 1: spans whose offsets verify. `occurrence` is not needed for them. One that
        // overlaps an accepted range is dropped; it must not fall back to another copy.
        var found: [(range: Range<String.Index>, span: CitationSpan)] = []
        var unverified: [CitationSpan] = []
        for item in order {
            guard let range = verifiedRange(of: item.span, in: message) else {
                unverified.append(item.span)
                continue
            }
            if found.contains(where: { $0.range.overlaps(range) }) { continue }
            found.append((range: range, span: item.span))
        }
        let verified = found

        // Pass 2: the rest, by text and occurrence.
        for span in unverified {
            if span.text.isEmpty || span.occurrence < 0 { continue }
            // Only spans with a different text shadow this one: same-text spans (occurrence 0,
            // 1, ...) are counted among themselves, exactly like the server does.
            let taken = found.filter { !sameText($0.span, span) }.map { $0.range }
            // The server may have skipped literal copies this search would count, so count from
            // the closest verified same-text span below this one, when there is one.
            let anchor = verified
                .filter { sameText($0.span, span) && $0.span.occurrence >= 0 && $0.span.occurrence < span.occurrence }
                .max { $0.span.occurrence < $1.span.occurrence }
            var rank = span.occurrence
            if let anchor = anchor {
                rank = span.occurrence - anchor.span.occurrence - 1
            }
            guard let range = locate(
                span.text,
                occurrence: rank,
                in: message,
                from: anchor?.range.upperBound,
                excluding: taken
            ) else { continue }
            if found.contains(where: { $0.range.overlaps(range) }) { continue }
            found.append((range: range, span: span))
        }
        found.sort { first, second in
            return first.range.lowerBound < second.range.lowerBound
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

    /// The range given by the span's UTF-16 offsets, or nil unless the code units there are
    /// exactly the span `text` (`String ==` would also accept canonically equivalent text).
    /// The range may end inside a grapheme cluster, e.g. before a combining mark.
    static func verifiedRange(of span: CitationSpan, in message: String) -> Range<String.Index>? {
        guard let start = span.start, let end = span.end,
              start >= 0, start < end, end <= message.utf16.count
        else { return nil }
        let range = String.Index(utf16Offset: start, in: message)..<String.Index(utf16Offset: end, in: message)
        guard message.utf16[range].elementsEqual(span.text.utf16) else { return nil }
        return range
    }

    private static func sameText(_ first: CitationSpan, _ second: CitationSpan) -> Bool {
        return first.text.utf16.elementsEqual(second.text.utf16)
    }

    /// Finds the `occurrence`-th (zero-based) literal match of `needle` in `message`, starting
    /// at `from` (the start of the message when nil), ignoring matches that overlap any range in `excluding` (they are not counted).
    /// The search advances one character at a time, like the web client's `indexOf` loop.
    static func locate(
        _ needle: String,
        occurrence: Int,
        in message: String,
        from: String.Index? = nil,
        excluding: [Range<String.Index>] = []
    ) -> Range<String.Index>? {
        var searchStart = from ?? message.startIndex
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
