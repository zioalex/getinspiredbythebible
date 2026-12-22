import CoreGraphics

/// Row packing for the follow-up chips (BITB-438): items left to right in reading order, wrapping to
/// a new row when the next one would not fit. Pure so it can be unit tested; `FlowLayout` mirrors the
/// result for right-to-left languages.
enum FlowPacking {
    struct Result: Equatable {
        var frames: [CGRect]
        var size: CGSize
    }

    static func place(sizes: [CGSize], maxWidth: CGFloat, spacing: CGFloat) -> Result {
        var frames: [CGRect] = []
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowHeight: CGFloat = 0
        var usedWidth: CGFloat = 0
        for size in sizes {
            if x > 0 && x + size.width > maxWidth {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            frames.append(CGRect(x: x, y: y, width: size.width, height: size.height))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
            usedWidth = max(usedWidth, x - spacing)
        }
        return Result(frames: frames, size: CGSize(width: usedWidth, height: y + rowHeight))
    }
}
