import CoreGraphics
import Foundation

/// The four things the first-launch spotlight tour points at, in order (BITB-444). Mirrors the four
/// Android `SpotlightTarget`s (menu, Bible version, language, input).
enum TourTarget: Int, CaseIterable, Hashable {
    case history
    case bibleVersion
    case language
    case input
}

/// Where the tour is. Pure state machine: `Next` advances, the last step's `Next` completes,
/// `Skip` ends it at any step. The caller records `tourSeen` once `isFinished` is true.
struct TourFlow: Equatable {
    enum Outcome: Equatable {
        case completed
        case skipped
    }

    /// The targets this run walks through, in order. All four by default; a layout without one of
    /// them (BITB-428) passes the ones that are on screen. Never empty.
    let steps: [TourTarget]

    private(set) var index = 0
    private(set) var outcome: Outcome?

    init(steps: [TourTarget] = TourTarget.allCases) {
        self.steps = steps.isEmpty ? TourTarget.allCases : steps
    }

    var isFinished: Bool { outcome != nil }
    var step: TourTarget { steps[index] }
    var stepNumber: Int { index + 1 }
    var stepCount: Int { steps.count }
    var isLastStep: Bool { index == steps.count - 1 }
    /// The tour counts as seen as soon as it is skipped or done.
    var shouldMarkSeen: Bool { isFinished }

    mutating func next() {
        if isFinished { return }
        if isLastStep {
            outcome = .completed
        } else {
            index += 1
        }
    }

    mutating func skip() {
        if isFinished { return }
        outcome = .skipped
    }
}

/// When the tour may start. Pure, so the gating is unit-tested.
enum TourGate {
    /// The steps whose target is on screen, in the canonical order. When nothing is known yet
    /// (no frame reported) all four are kept, as before.
    static func availableSteps(known: Set<TourTarget>) -> [TourTarget] {
        if known.isEmpty { return TourTarget.allCases }
        return TourTarget.allCases.filter { known.contains($0) }
    }

    /// - Parameters:
    ///   - tourSeen: the stored flag.
    ///   - replayRequested: the user asked for the tour in Settings (ignores `tourSeen` and the
    ///     chat being empty).
    ///   - modalShowing: the About intro or What's New sheet is on screen (the tour waits for it).
    ///   - chatIsEmpty: the first-launch tour only runs on an empty chat.
    ///   - historyFrameKnown / inputFrameKnown: the two anchors the tour starts after.
    ///   - waitElapsed: the bounded wait for the frames is over; the tour starts without them.
    static func shouldStart(
        tourSeen: Bool,
        replayRequested: Bool,
        modalShowing: Bool,
        chatIsEmpty: Bool,
        historyFrameKnown: Bool,
        inputFrameKnown: Bool,
        waitElapsed: Bool
    ) -> Bool {
        if modalShowing { return false }
        if !replayRequested && (tourSeen || !chatIsEmpty) { return false }
        return (historyFrameKnown && inputFrameKnown) || waitElapsed
    }

    /// True when everything but the frames allows the tour, so waiting for the frames makes sense.
    static func canWaitForFrames(
        tourSeen: Bool,
        replayRequested: Bool,
        modalShowing: Bool,
        chatIsEmpty: Bool
    ) -> Bool {
        return shouldStart(
            tourSeen: tourSeen,
            replayRequested: replayRequested,
            modalShowing: modalShowing,
            chatIsEmpty: chatIsEmpty,
            historyFrameKnown: true,
            inputFrameKnown: true,
            waitElapsed: false
        )
    }
}

/// Where the tooltip card goes (all values in points, in the overlay's local space).
struct TourCardPlacement: Equatable {
    /// Card left edge and top edge.
    let left: CGFloat
    let top: CGFloat
    let width: CGFloat
    /// Arrow centre relative to `left`; nil when there is no target (centred card, no arrow).
    let arrowX: CGFloat?
    /// True when the card sits below the target (arrow on the card's top edge).
    let below: Bool
}

/// Pure placement of the tooltip card next to a target, ported from Android
/// `computeBubblePlacement` (SpotlightPlacement.kt).
enum TourPlacement {
    static let holePadding: CGFloat = 8
    static let holeCornerRadius: CGFloat = 16
    static let margin: CGFloat = 16
    static let gap: CGFloat = 12
    static let maxCardWidth: CGFloat = 360
    static let arrowWidth: CGFloat = 16
    static let arrowHeight: CGFloat = 8
    static let arrowEdgeInset: CGFloat = 12

    /// A frame the tour can trust: finite, not empty and at least partly inside the container.
    static func isUsable(_ frame: CGRect?, in container: CGSize) -> Bool {
        guard let frame = frame else { return false }
        if !(frame.origin.x.isFinite && frame.origin.y.isFinite && frame.width.isFinite && frame.height.isFinite) {
            return false
        }
        if frame.width <= 0 || frame.height <= 0 { return false }
        return frame.intersects(CGRect(origin: .zero, size: container))
    }

    /// - A target in the top half of the container gets the card below it, otherwise above it.
    /// - The card does not overlap the hole (the target grown by `holePadding`) unless the container
    ///   is too short for that, then staying on screen wins.
    /// - Horizontally the card is clamped inside `margin`; only the arrow slides to stay under the
    ///   target. Vertically it stays between `topInset + margin` and `bottomInset + margin`; if both
    ///   bounds cannot hold, the top bound wins.
    /// - A nil target (frame unknown) centres the card without an arrow. Degenerate inputs never trap.
    static func compute(
        target: CGRect?,
        container: CGSize,
        cardHeight: CGFloat,
        topInset: CGFloat,
        bottomInset: CGFloat
    ) -> TourCardPlacement {
        let width = max(0, min(container.width - 2 * margin, maxCardWidth))
        let minTop = topInset + margin
        let maxTop = container.height - bottomInset - margin - cardHeight
        guard let target = target else {
            let centred = (container.height - cardHeight) / 2
            let top = max(minTop, min(centred, maxTop))
            return TourCardPlacement(left: (container.width - width) / 2, top: top, width: width, arrowX: nil, below: true)
        }

        let below = target.midY < container.height / 2
        let minLeft = margin
        let maxLeft = container.width - margin - width
        let left = maxLeft < minLeft ? margin : min(max(target.midX - width / 2, minLeft), maxLeft)

        let minArrow = arrowEdgeInset + arrowWidth / 2
        let maxArrow = width - arrowEdgeInset - arrowWidth / 2
        let arrowX = maxArrow < minArrow ? width / 2 : min(max(target.midX - left, minArrow), maxArrow)

        let rawTop: CGFloat
        if below {
            rawTop = min(max(target.maxY + holePadding + gap, minTop), maxTop)
        } else {
            rawTop = min(target.minY - holePadding - gap - cardHeight, maxTop)
        }
        return TourCardPlacement(left: left, top: max(rawTop, minTop), width: width, arrowX: arrowX, below: below)
    }
}
