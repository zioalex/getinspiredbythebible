import Foundation
import SwiftUI
import VoxQuietaCore

/// Turns a message plus the server's citation spans into styled text with tappable verse links.
/// Verse references are never detected here: `CitationRenderer` locates each span by literal text
/// and occurrence (no verse regex on iOS, BITB-059).
enum MessageText {
    static let linkScheme = "vqverse"

    struct Rendered {
        let attributed: AttributedString
        /// Citation targets keyed by the segment index carried in each link.
        let targets: [Int: VerseTarget]

        func target(for url: URL) -> VerseTarget? {
            guard let index = MessageText.segmentIndex(from: url) else { return nil }
            return targets[index]
        }
    }

    static func render(content: String, citations: [CitationSpan]) -> Rendered {
        let segments = CitationRenderer.segments(for: content, citations: citations)
        return render(segments: segments)
    }

    static func render(segments: [MessageSegment]) -> Rendered {
        var result = AttributedString()
        var targets: [Int: VerseTarget] = [:]
        for (index, segment) in segments.enumerated() {
            var piece = AttributedString(segment.displayText)
            if case .citation(let reference, let text, _) = segment {
                piece.link = URL(string: "\(linkScheme):\(index)")
                piece.swiftUI.underlineStyle = Text.LineStyle.single
                targets[index] = VerseTarget(
                    book: reference.book,
                    chapter: reference.chapter,
                    verse: reference.verse,
                    verseEnd: reference.verseEnd,
                    title: text
                )
            }
            result.append(piece)
        }
        return Rendered(attributed: result, targets: targets)
    }

    /// Reads the segment index back out of a link made by `render` (nil for any other URL).
    static func segmentIndex(from url: URL) -> Int? {
        let prefix = linkScheme + ":"
        let text = url.absoluteString
        guard text.hasPrefix(prefix) else { return nil }
        return Int(String(text.dropFirst(prefix.count)))
    }
}
