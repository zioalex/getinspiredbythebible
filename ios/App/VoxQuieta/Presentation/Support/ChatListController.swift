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
    /// Set while older messages are being added: the row at the top of the screen, how far below
    /// the offset it was (`screen`), and where it and the content's end were.
    private var keep: (id: String, screen: CGFloat, minY: CGFloat, height: CGFloat)?
    private var isHolding = false
    /// Counts the pages added, so an old timeout cannot drop a newer anchor.
    private var loads = 0
    private var loadScheduled = false
    /// Where the reader is, noted while the width is unchanged.
    private var position: ReadingPosition?
    private var width: CGFloat = 0
    /// The content size once the last change of it had been laid out.
    private var size = CGSize.zero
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
        guard probe.window != nil, let list = ScrollTrace.scrollView(near: probe) else { return }
        // The probe is laid out again when the content's width changes.
        if list === scrollView {
            checkWidth(list)
            return
        }
        scrollView = list
        keep = nil
        width = list.bounds.width
        size = list.contentSize
        isRestoringWidth = false
        observations = [
            list.observe(\.contentOffset) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.offsetChanged(list) }
            },
            list.observe(\.contentSize) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.sizeChanged(list) }
            },
            list.observe(\.bounds) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.checkWidth(list) }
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
        let screen = anchor.minY - list.contentOffset.y
        let height = list.contentSize.height
        guard onLoadEarlier?() == true else { return }
        keep = (id: id, screen: screen, minY: anchor.minY, height: height)
        loads += 1
        let load = loads
        // The new rows may be placed some passes after the content size changes.
        DispatchQueue.main.async { [weak self] in
            DispatchQueue.main.async { self?.holdAnchor(layingOut: true) }
        }
        for delay in [0.1, 0.25, 0.5] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                guard let self = self, self.loads == load else { return }
                self.holdAnchor(layingOut: true)
                if delay == 0.5 { self.keep = nil }
            }
        }
    }

    /// Puts the anchor row back where it was on screen. The offset comes from the row's current
    /// place, never from the current offset, so running this again changes nothing.
    private func holdAnchor(layingOut: Bool) {
        guard !isHolding, let kept = keep, let list = scrollView else { return }
        isHolding = true
        defer { isHolding = false }
        if layingOut { list.layoutIfNeeded() }
        // Until both the row and the content's end have moved, the new rows are not placed.
        guard list.contentSize.height > kept.height + 0.5,
              let anchor = frame(of: rows[kept.id]?.view, in: list),
              anchor.minY > kept.minY + 0.5 else { return }
        let target = anchor.minY - kept.screen
        if abs(list.contentOffset.y - target) > 0.5 {
            list.contentOffset.y = target
        }
        // Never fight a finger or its momentum.
        if list.isTracking || list.isDecelerating { keep = nil }
    }

    private func endOffset(of list: UIScrollView) -> CGFloat {
        let inset = list.adjustedContentInset
        return max(-inset.top, list.contentSize.height + inset.bottom - list.bounds.height)
    }

    /// Notes where the reader is, from a change of the offset only. A change that comes with a new
    /// content size or width is a layout pass moving the rows, not the reader.
    private func notePosition(_ list: UIScrollView) {
        guard !isRestoringWidth, keep == nil, list.bounds.width == width, list.contentSize == size,
              let id = topRowId(in: list),
              let row = frame(of: rows[id]?.view, in: list) else { return }
        let top = list.contentOffset.y + list.adjustedContentInset.top
        position = ReadingPosition(
            id: id,
            into: top - row.minY,
            rowHeight: row.height,
            atEnd: list.contentOffset.y >= endOffset(of: list) - 2
        )
    }

    /// A new width (rotation, sidebar) rewraps every row: the noted position is restored.
    private func checkWidth(_ list: UIScrollView) {
        guard list.bounds.width != width else { return }
        width = list.bounds.width
        guard position != nil, !isRestoringWidth else { return }
        isRestoringWidth = true
        // Again later, for rows placed late and when a rotation or sidebar animation is over.
        DispatchQueue.main.async { [weak self] in self?.restorePosition() }
        for delay in [0.1, 0.35, 0.5] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                self?.restorePosition()
                if delay == 0.5, let self = self {
                    self.isRestoringWidth = false
                    self.size = self.scrollView?.contentSize ?? .zero
                }
            }
        }
    }

    /// Absolute, from the saved row's current place, so it is safe to run again.
    private func restorePosition() {
        guard isRestoringWidth, let list = scrollView, let saved = position else { return }
        if list.isTracking || list.isDecelerating {
            isRestoringWidth = false
            return
        }
        list.layoutIfNeeded()
        var target = endOffset(of: list)
        if !saved.atEnd {
            guard let row = frame(of: rows[saved.id]?.view, in: list) else { return }
            target = min(target, row.minY + saved.into(rowHeight: row.height) - list.adjustedContentInset.top)
        }
        if abs(list.contentOffset.y - target) > 0.5 {
            list.contentOffset.y = target
        }
    }

    private func frame(of view: UIView?, in list: UIScrollView) -> CGRect? {
        guard let view = view, view.window != nil, view.isDescendant(of: list),
              view.bounds.height > 0 else { return nil }
        return view.convert(view.bounds, to: list)
    }

    private func offsetChanged(_ list: UIScrollView) {
        checkWidth(list)
        notePosition(list)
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
        holdAnchor(layingOut: false)
        checkWidth(list)
        // After the pass, in which the width may still change.
        DispatchQueue.main.async { [weak self, weak list] in
            guard let self = self, let list = list else { return }
            self.checkWidth(list)
            self.size = list.contentSize
        }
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
