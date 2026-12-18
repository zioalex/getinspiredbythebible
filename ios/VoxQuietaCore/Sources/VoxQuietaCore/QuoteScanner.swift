import Foundation

/// Finds quoted passages in a message so the app can show them in serif italic on an amber tint
/// (BITB-437). This mirrors Android's `QUOTE_HIGHLIGHT_REGEX` pair for pair, but it is a plain
/// character scanner: iOS has no regular expressions anywhere (BITB-087, BITB-059), and it never
/// looks for verse references (the server's citation spans are the only source for those).
///
/// A quote starts at an opening mark, runs over at least `minimumContentLength` code points that
/// are neither a closing mark nor a line break, and ends at the first closing mark.
///   * Opening: straight double, left and right curly double, guillemet open, German low-9,
///     CJK corner bracket open, CJK double angle bracket open.
///   * Closing: straight double, right and left curly double, guillemet close, CJK corner
///     bracket close, CJK double angle bracket close.
/// A quote never crosses a line break, and an unclosed or too short quote matches nothing.
/// Offsets are UTF-16 code units; the minimum length counts code points, like Android's regex.
public enum QuoteScanner {
    /// Android requires three content characters between the marks.
    public static let minimumContentLength = 3

    private static let openingMarks: Set<UInt16> = [
        0x0022, 0x201C, 0x201D, 0x00AB, 0x201E, 0x300C, 0x300A,
    ]
    private static let closingMarks: Set<UInt16> = [
        0x0022, 0x201D, 0x201C, 0x00BB, 0x300D, 0x300B,
    ]
    private static let lineFeed: UInt16 = 0x000A

    /// Code points in a run of UTF-16 units: low surrogates are the second half of a pair and do
    /// not count, so an emoji is one character, as in Android's regex (Java counts code points).
    private static func contentLength(_ units: ArraySlice<UInt16>) -> Int {
        var length = 0
        for unit in units where !(unit >= 0xDC00 && unit <= 0xDFFF) {
            length += 1
        }
        return length
    }

    /// The quoted passages (marks included) as ranges of UTF-16 offsets, in order, never overlapping.
    public static func quotedRanges(in text: String) -> [Range<Int>] {
        let units = Array(text.utf16)
        var result: [Range<Int>] = []
        var index = 0
        while index < units.count {
            guard openingMarks.contains(units[index]) else {
                index += 1
                continue
            }
            var end = index + 1
            while end < units.count && !closingMarks.contains(units[end]) && units[end] != lineFeed {
                end += 1
            }
            let closed = end < units.count && closingMarks.contains(units[end])
            if !closed {
                // No closing mark before the line ends: every opening mark up to here fails the
                // same way, so continue from the stop.
                index = end
            } else if contentLength(units[(index + 1)..<end]) >= minimumContentLength {
                result.append(index..<(end + 1))
                index = end + 1
            } else {
                index += 1
            }
        }
        return result
    }

    /// The quoted passages as substrings of `text` (marks included), in order.
    public static func quotedPassages(in text: String) -> [String] {
        let units = Array(text.utf16)
        return quotedRanges(in: text).map { range in
            return String(decoding: units[range], as: UTF16.self)
        }
    }
}
