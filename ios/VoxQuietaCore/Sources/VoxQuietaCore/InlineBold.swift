import Foundation

/// Finds `**bold**` in an answer, by hand (no regular expressions, BITB-059/BITB-448).
///
/// The model writes verse references as `**Luke 1:1**` (or `** luca 1:1 **`); Android and the web
/// render that as bold, so the iPhone must not show the asterisks. All offsets are UTF-16 offsets
/// into the string that was scanned.
///
/// Rules, deliberately conservative:
/// - A marker is exactly two asterisks. A longer run (`***`, `****`) is literal text, so a
///   `****` divider or an empty pair is never touched.
/// - An opening marker pairs with the next two-asterisk run on the same line. The text between
///   them must hold something other than whitespace and asterisks; it may start or end with
///   spaces (`** luca 1:1 **`).
/// - A pair never spans a line break; an unpaired marker stays as written.
/// - A single `*` (list bullet `* item`, a footnote star) is never emphasis.
/// - Pairs work inside a word too (`a**b**c`), which is what CJK text without spaces needs.
public struct InlineBold: Equatable, Sendable {
    /// The two-unit marker ranges to remove.
    public let markers: [Range<Int>]
    /// The ranges between each pair of markers, to show bold (marker-free neighbours excluded).
    public let bold: [Range<Int>]

    public static let none = InlineBold(markers: [], bold: [])

    public static func scan(_ text: String) -> InlineBold {
        let units = Array(text.utf16)
        let star: UInt16 = 42
        let lineFeed: UInt16 = 10
        let carriageReturn: UInt16 = 13
        var markers: [Range<Int>] = []
        var bold: [Range<Int>] = []

        func runLength(at start: Int) -> Int {
            var end = start
            while end < units.count && units[end] == star { end += 1 }
            return end - start
        }

        var index = 0
        while index < units.count {
            if units[index] != star {
                index += 1
                continue
            }
            let length = runLength(at: index)
            if length != 2 {
                index += length
                continue
            }
            // Look for the closing run of exactly two asterisks on the same line.
            var probe = index + 2
            var hasContent = false
            var close: Int? = nil
            while probe < units.count {
                let unit = units[probe]
                if unit == lineFeed || unit == carriageReturn { break }
                if unit == star {
                    let closing = runLength(at: probe)
                    if closing == 2 {
                        close = probe
                        break
                    }
                    probe += closing
                    continue
                }
                if !isWhitespace(unit) { hasContent = true }
                probe += 1
            }
            if let close = close, hasContent {
                markers.append(index..<(index + 2))
                markers.append(close..<(close + 2))
                bold.append((index + 2)..<close)
                index = close + 2
            } else {
                index += 2
            }
        }
        return InlineBold(markers: markers, bold: bold)
    }

    /// The text with every paired marker removed.
    public static func strip(_ text: String) -> String {
        let found = scan(text)
        if found.markers.isEmpty { return text }
        let units = Array(text.utf16)
        var kept: [UInt16] = []
        kept.reserveCapacity(units.count)
        var markerIndex = 0
        var position = 0
        while position < units.count {
            if markerIndex < found.markers.count && found.markers[markerIndex].lowerBound == position {
                position = found.markers[markerIndex].upperBound
                markerIndex += 1
                continue
            }
            kept.append(units[position])
            position += 1
        }
        return String(decoding: kept, as: UTF16.self)
    }

    private static func isWhitespace(_ unit: UInt16) -> Bool {
        // ASCII space and controls, no-break space, ideographic space.
        return unit <= 32 || unit == 0xA0 || unit == 0x3000
    }
}
