import Foundation
import SwiftUI
import VoxQuietaCore

/// Turns a message plus the server's citation spans into styled text with tappable verse links.
/// Verse references are never detected here: `CitationRenderer` locates each span by its verified
/// offsets, else by literal text and occurrence (no verse regex on iOS, BITB-059).
enum MessageText {
    static let linkScheme = "vqverse"

    struct Rendered {
        let attributed: AttributedString
        /// Citation targets keyed by the segment index carried in each link.
        let targets: [Int: VerseTarget]
        /// The quoted passages that got the serif italic amber look, marks included.
        var quotedPassages: [String] = []

        func target(for url: URL) -> VerseTarget? {
            guard let index = MessageText.segmentIndex(from: url) else { return nil }
            return targets[index]
        }
    }

    /// The assistant text as displayed: the machine trailer (`<!-- VERSES: ... -->`,
    /// `<!-- FOLLOWUPS: ... -->`, also half-received while streaming) removed, BITB-446. Stripping
    /// a trailing section leaves earlier offsets and matches valid. Text after a removed comment
    /// shifts, so its offsets no longer verify and `CitationRenderer` falls back to literal text;
    /// a span that only occurred in the trailer finds no match and degrades to plain text.
    /// `isStreaming` also hides a dangling `<`, `<!`, `<!-` at the end; a finished answer keeps it.
    static func displayText(_ content: String, isStreaming: Bool = false) -> String {
        return AnswerTrailer.strip(content, trimDanglingOpener: isStreaming)
    }

    /// The answer as spoken by VoiceOver and used for the emptiness checks: trailer removed and `**bold**`
    /// markers removed (BITB-448). Never used for citation matching, see `render(segments:)`.
    static func plainText(_ content: String, isStreaming: Bool = false) -> String {
        return InlineBold.strip(displayText(content, isStreaming: isStreaming))
    }

    static func render(content: String, citations: [CitationSpan], isStreaming: Bool = false) -> Rendered {
        let segments = CitationRenderer.segments(for: displayText(content, isStreaming: isStreaming), citations: citations)
        return render(segments: segments)
    }

    /// Citation segments become amber underlined links (the amber comes from the tint the bubble
    /// applies to link runs). Text inside quotation marks, found by `QuoteScanner` over the whole
    /// plain message, becomes serif italic on an amber tint, also across a citation boundary.
    ///
    /// `**bold**` (BITB-448): citations are matched on the text WITH its markers, because the
    /// server's `text` + `occurrence` count literal matches in the original answer and a marker
    /// never changes how often a reference string occurs, and the server's offsets count them too
    /// (BITB-422). The markers are removed only here, when
    /// the styled runs are built: marker ranges become cut points, are dropped, and the text
    /// between a pair gets bold on top of whatever the run already has (link underline, quote
    /// look). A citation span whose own text contains a marker simply loses those two characters.
    static func render(segments: [MessageSegment]) -> Rendered {
        let plain = segments.map { $0.displayText }.joined()
        let quoteRanges = QuoteScanner.quotedRanges(in: plain)
        let emphasis = InlineBold.scan(plain)
        let units = Array(plain.utf16)

        // Every place the styling can change, in UTF-16 offsets: segment edges and quote edges.
        var cuts: Set<Int> = [0, units.count]
        var segmentStarts: [Int] = []
        var offset = 0
        for segment in segments {
            segmentStarts.append(offset)
            offset += segment.displayText.utf16.count
            cuts.insert(offset)
        }
        for range in quoteRanges {
            cuts.insert(range.lowerBound)
            cuts.insert(range.upperBound)
        }
        for range in emphasis.markers + emphasis.bold {
            cuts.insert(range.lowerBound)
            cuts.insert(range.upperBound)
        }
        let ordered = cuts.sorted()

        var result = AttributedString()
        var targets: [Int: VerseTarget] = [:]
        var segmentIndex = 0
        for position in 0..<max(ordered.count - 1, 0) {
            let from = ordered[position]
            let to = ordered[position + 1]
            if from >= to { continue }
            // Marker characters are not shown.
            if emphasis.markers.contains(where: { $0.lowerBound <= from && to <= $0.upperBound }) { continue }
            while segmentIndex + 1 < segments.count && segmentStarts[segmentIndex + 1] <= from {
                segmentIndex += 1
            }
            var piece = AttributedString(String(decoding: units[from..<to], as: UTF16.self))
            if segmentIndex < segments.count, case .citation(let reference, let text, _) = segments[segmentIndex] {
                piece.link = URL(string: "\(linkScheme):\(segmentIndex)")
                piece.swiftUI.underlineStyle = Text.LineStyle.single
                targets[segmentIndex] = VerseTarget(
                    book: reference.book,
                    chapter: reference.chapter,
                    verse: reference.verse,
                    verseEnd: reference.verseEnd,
                    title: text
                )
            }
            // Verse links are always bold, like Android and the web, whether or not the model wrote `**`.
            let isBold = piece.link != nil || emphasis.bold.contains(where: { $0.lowerBound <= from && to <= $0.upperBound })
            if quoteRanges.contains(where: { $0.lowerBound <= from && to <= $0.upperBound }) {
                piece.swiftUI.font = isBold ? Theme.quoteFont().bold() : Theme.quoteFont()
                // A link run keeps the link colour (the bubble's amber tint); quote text colour is for plain runs.
                if piece.link == nil {
                    piece.swiftUI.foregroundColor = Theme.quoteText
                }
                piece.swiftUI.backgroundColor = Theme.quoteBackground
            }
            if isBold {
                // Also set on quote runs (whose font is already bold): harmless, and it marks the run for tests.
                piece.inlinePresentationIntent = .stronglyEmphasized
            }
            result.append(piece)
        }
        let passages = quoteRanges.map { InlineBold.strip(String(decoding: units[$0], as: UTF16.self)) }
        return Rendered(attributed: result, targets: targets, quotedPassages: passages)
    }

    /// Reads the segment index back out of a link made by `render` (nil for any other URL).
    static func segmentIndex(from url: URL) -> Int? {
        let prefix = linkScheme + ":"
        let text = url.absoluteString
        guard text.hasPrefix(prefix) else { return nil }
        return Int(String(text.dropFirst(prefix.count)))
    }
}
