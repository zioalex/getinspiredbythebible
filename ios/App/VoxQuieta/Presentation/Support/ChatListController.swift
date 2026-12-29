import UIKit

/// The row at the top of the screen and how far into it the screen starts.
struct ReadingPosition: Equatable {
    let id: String
    /// Points of the row above the top of the screen; negative when the row starts below it.
    let into: CGFloat
    let rowHeight: CGFloat
    let atEnd: Bool

    /// The same place in the row once its height has changed.
    func into(rowHeight newHeight: CGFloat) -> CGFloat {
        guard into > 0, rowHeight > 0 else { return into }
        return into / rowHeight * newHeight
    }
}

/// The UIKit side of the chat list (BITB-558): watches the scroll view, knows where each row is,
/// asks for older messages near the top and keeps the screen still while they are added. It lives
/// in `ChatShellModel`, so a layout change keeps what it knows.
@MainActor
final class ChatListController {
    /// How close to the top of the content the user has to scroll for older messages to be added.
    static let nearTop: CGFloat = 200

    var follow = ReplyFollowRule()
    /// Adds older messages; false when there are none.
    var onLoadEarlier: (() -> Bool)?
    /// The user scrolled: the id of the message now at the top of the screen.
    var onUserScroll: ((String) -> Void)?
    private(set) weak var scrollView: UIScrollView?

    private struct Row {
        weak var view: UIView?
    }

    private var rows: [String: Row] = [:]
    private var observations: [NSKeyValueObservation] = []
    /// Set while older messages are being added: the row at the top of the screen and where it
    /// was in the content.
    private var keep: (id: String, minY: CGFloat)?
    /// Counts the pages added, so an old timeout cannot drop a newer anchor.
    private var loads = 0
    private var loadScheduled = false
    /// Where the reader is, noted while the width is unchanged.
    private var position: ReadingPosition?
    private var width: CGFloat = 0
    private var isRestoringWidth = false

    /// A send or another chat.
    func restart() {
        follow.restart()
        keep = nil
        position = nil
    }

    func register(row view: UIView, id: String) {
        rows[id] = Row(view: view)
    }

    /// Finds the scroll view above `probe` and starts watching it.
    func attach(probe: UIView) {
        guard probe.window != nil,
              let list = ScrollTrace.scrollView(near: probe),
              list !== scrollView else { return }
        scrollView = list
        keep = nil
        width = list.bounds.width
        isRestoringWidth = false
        observations = [
            list.observe(\.contentOffset) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.offsetChanged(list) }
            },
            list.observe(\.contentSize) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.sizeChanged(list) }
            },
        ]
    }

    /// How far below the top of the screen the message starts; nil when its row has no size yet.
    func distanceFromTop(of id: String) -> CGFloat? {
        guard let list = scrollView, let frame = frame(of: rows[id]?.view, in: list) else { return nil }
        return frame.minY - (list.contentOffset.y + list.adjustedContentInset.top)
    }

    /// Adds older messages without moving what is on screen.
    func loadEarlier() {
        loadScheduled = false
        guard keep == nil, let list = scrollView, let id = topRowId(in: list),
              let anchor = frame(of: rows[id]?.view, in: list) else { return }
        guard onLoadEarlier?() == true else { return }
        keep = (id: id, minY: anchor.minY)
        loads += 1
        let load = loads
        // In case the rows are not placed yet when the content size changes.
        DispatchQueue.main.async { [weak self] in
            DispatchQueue.main.async { self?.holdAnchor() }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            guard let self = self, self.loads == load else { return }
            self.holdAnchor()
            self.keep = nil
        }
    }

    /// Moves the offset by as far as the older messages pushed the anchor row down. A shift, not a
    /// new position, so a finger still moving and a reply growing below are left alone.
    private func holdAnchor() {
        guard let kept = keep, let list = scrollView,
              let anchor = frame(of: rows[kept.id]?.view, in: list) else { return }
        let shift = anchor.minY - kept.minY
        // Not placed yet.
        guard shift > 0.5 else { return }
        keep = nil
        let target = list.contentOffset.y + shift
        list.contentOffset.y = target
        // SwiftUI may write its own offset afterwards; put the position back if it did.
        DispatchQueue.main.async { [weak list] in
            guard let list = list, abs(list.contentOffset.y - target) > shift / 2 else { return }
            list.contentOffset.y += shift
        }
    }

    private func endOffset(of list: UIScrollView) -> CGFloat {
        let inset = list.adjustedContentInset
        return max(-inset.top, list.contentSize.height + inset.bottom - list.bounds.height)
    }

    /// Notes where the reader is. A new width (rotation, sidebar) rewraps every row, so the noted
    /// position is restored instead.
    private func track(_ list: UIScrollView) {
        if list.bounds.width != width {
            width = list.bounds.width
            guard position != nil, !isRestoringWidth else { return }
            isRestoringWidth = true
            DispatchQueue.main.async { [weak self] in self?.restorePosition() }
            // Once more when a rotation or sidebar animation is over.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in
                self?.restorePosition()
                self?.isRestoringWidth = false
            }
            return
        }
        guard !isRestoringWidth, keep == nil, let id = topRowId(in: list),
              let row = frame(of: rows[id]?.view, in: list) else { return }
        let top = list.contentOffset.y + list.adjustedContentInset.top
        position = ReadingPosition(
            id: id,
            into: top - row.minY,
            rowHeight: row.height,
            atEnd: list.contentOffset.y >= endOffset(of: list) - 2
        )
    }

    private func restorePosition() {
        guard isRestoringWidth, let list = scrollView, let saved = position, !list.isDragging else { return }
        list.layoutIfNeeded()
        var target = endOffset(of: list)
        if !saved.atEnd {
            guard let row = frame(of: rows[saved.id]?.view, in: list) else { return }
            target = min(target, row.minY + saved.into(rowHeight: row.height) - list.adjustedContentInset.top)
        }
        list.contentOffset.y = target
    }

    private func frame(of view: UIView?, in list: UIScrollView) -> CGRect? {
        guard let view = view, view.window != nil, view.isDescendant(of: list),
              view.bounds.height > 0 else { return nil }
        return view.convert(view.bounds, to: list)
    }

    private func offsetChanged(_ list: UIScrollView) {
        track(list)
        let dragging = list.isDragging
        // Only the user's own scrolling counts, never a layout pass or the app's `scrollTo`.
        guard dragging || list.isTracking || list.isDecelerating || UIAccessibility.isVoiceOverRunning else {
            return
        }
        if dragging { follow.userDragged() }
        if let id = topRowId(in: list) { onUserScroll?(id) }
        if keep == nil && !loadScheduled
            && list.contentOffset.y + list.adjustedContentInset.top < ChatListController.nearTop {
            loadScheduled = true
            // Not from inside a layout pass.
            DispatchQueue.main.async { [weak self] in self?.loadEarlier() }
        }
    }

    private func sizeChanged(_ list: UIScrollView) {
        holdAnchor()
        track(list)
    }

    func topRowId(in list: UIScrollView) -> String? {
        let top = list.contentOffset.y + list.adjustedContentInset.top
        var best: (id: String, minY: CGFloat)?
        for (id, row) in rows {
            guard let frame = frame(of: row.view, in: list), frame.maxY > top + 1 else { continue }
            if let current = best, current.minY <= frame.minY { continue }
            best = (id: id, minY: frame.minY)
        }
        return best?.id
    }
}
