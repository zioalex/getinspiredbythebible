import UIKit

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
    /// Set while older messages are being added: the distance from the offset to the content's end,
    /// and the content height before.
    private var keep: (distance: CGFloat, height: CGFloat)?
    private var loadScheduled = false

    /// A send or another chat.
    func restart() {
        follow.restart()
        keep = nil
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
        guard keep == nil, let list = scrollView else { return }
        let height = list.contentSize.height
        let distance = height - list.contentOffset.y
        guard onLoadEarlier?() == true else { return }
        keep = (distance: distance, height: height)
    }

    private func frame(of view: UIView?, in list: UIScrollView) -> CGRect? {
        guard let view = view, view.window != nil, view.isDescendant(of: list),
              view.bounds.height > 0 else { return nil }
        return view.convert(view.bounds, to: list)
    }

    private func offsetChanged(_ list: UIScrollView) {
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
        guard let kept = keep, list.contentSize.height > kept.height + 0.5 else { return }
        keep = nil
        let added = list.contentSize.height - kept.height
        restore(distance: kept.distance, in: list)
        // SwiftUI may write its own offset after the size; put the position back if it did.
        DispatchQueue.main.async { [weak self, weak list] in
            guard let list = list else { return }
            if abs(list.contentSize.height - list.contentOffset.y - kept.distance) > added / 2 {
                self?.restore(distance: kept.distance, in: list)
            }
        }
    }

    private func restore(distance: CGFloat, in list: UIScrollView) {
        list.contentOffset = CGPoint(x: list.contentOffset.x, y: list.contentSize.height - distance)
    }

    private func topRowId(in list: UIScrollView) -> String? {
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
