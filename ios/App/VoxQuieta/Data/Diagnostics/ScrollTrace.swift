import SwiftUI
import UIKit

/// Where the chat list is, for the diagnostic log (BITB-558: the list goes blank on the reporter's
/// phone and not in the simulator). Numbers only, never any text.
@MainActor
final class ScrollTrace {
    /// A view inside the list's content; the scroll view is found above it.
    weak var probe: UIView?

    private let log: DiagnosticLog
    private let now: () -> Date
    private let settleSeconds: Double
    /// The index of the oldest message in the list (`MessageWindow`).
    var firstRow: () -> Int = { 0 }
    private var lastDrag = Date.distantPast
    private var lastStreaming = Date.distantPast
    private var sawText = false

    init(log: DiagnosticLog = DiagnosticLog.shared, now: @escaping () -> Date = { Date() }, settleSeconds: Double = 0.6) {
        self.log = log
        self.now = now
        self.settleSeconds = settleSeconds
    }

    /// Logs the position now and again once the layout has settled.
    func note(_ event: String, messages: Int) {
        record(event, messages: messages)
        let delay = UInt64(settleSeconds * 1_000_000_000)
        Task { [weak self] in
            try? await Task.sleep(nanoseconds: delay)
            self?.record(event + " settled", messages: messages)
        }
    }

    func replyChanged(streaming: Bool, messages: Int) {
        if streaming { sawText = false }
        note(streaming ? "reply start" : "reply end", messages: messages)
    }

    /// Called on every change of the reply's text: logs the first text, then every 2 seconds.
    func textChanged(hasText: Bool, streaming: Bool, messages: Int) {
        guard streaming, hasText else { return }
        if !sawText {
            sawText = true
            lastStreaming = now()
            note("first text", messages: messages)
        } else if now().timeIntervalSince(lastStreaming) >= 2 {
            lastStreaming = now()
            record("streaming", messages: messages)
        }
    }

    /// Called all through a drag: logs where the list was when the drag began, which after a blank
    /// screen is the position that showed nothing.
    func dragChanged(messages: Int) {
        let time = now()
        if time.timeIntervalSince(lastDrag) >= 1 {
            note("drag", messages: messages)
        }
        lastDrag = time
    }

    private var scrollView: UIScrollView? {
        return probe.flatMap { ScrollTrace.scrollView(near: $0) }
    }

    /// The scroll view above the probe; failing that, the tallest one nearest to it.
    static func scrollView(near probe: UIView) -> UIScrollView? {
        var view = probe.superview
        while let current = view, !(current is UIScrollView) {
            view = current.superview
        }
        if let above = view as? UIScrollView { return above }
        var near = probe.superview
        while let current = near {
            let lists = ScrollTrace.scrollViews(in: current)
            if let list = lists.max(by: { $0.bounds.height < $1.bounds.height }) { return list }
            near = current.superview
        }
        return nil
    }

    /// Text views are scroll views too, and are not the list.
    private static func scrollViews(in view: UIView) -> [UIScrollView] {
        if view is UITextView { return [] }
        if let list = view as? UIScrollView { return [list] }
        return view.subviews.flatMap { scrollViews(in: $0) }
    }

    /// A broken layout can hold a value that is not a number, which `Int` would crash on.
    private func whole(_ value: CGFloat) -> String {
        return value.isFinite && abs(value) < 1e9 ? String(Int(value)) : "bad"
    }

    /// "end" is how far the list is past its last position (negative: above it).
    private func record(_ event: String, messages: Int) {
        var line = "scroll \(event):"
        if let list = scrollView {
            let inset = list.adjustedContentInset
            // Content shorter than the list rests at the top, not above it.
            let last = max(-inset.top, list.contentSize.height + inset.bottom - list.bounds.height)
            line += " y \(whole(list.contentOffset.y)) of \(whole(list.contentSize.height))"
            line += " view \(whole(list.bounds.height)) top \(whole(inset.top))"
            line += " end \(whole(list.contentOffset.y - last))"
        } else {
            line += probe == nil ? " no probe" : " no list"
        }
        // "rows" are the messages the list holds: the newest ones, from `firstRow` on.
        let first = min(max(0, firstRow()), messages)
        let count = messages - first
        line += " rows \(count) from \(count > 0 ? first : -1) to \(count > 0 ? messages - 1 : -1) msgs \(messages)"
        log.record(.info, .chat, line)
    }
}

/// An invisible view in the list's content that lets `ScrollTrace` find the scroll view.
struct ScrollViewProbe: UIViewRepresentable {
    let trace: ScrollTrace
    /// Called once the view is in a window, and after its size changes.
    var onAttach: (@MainActor (UIView) -> Void)?

    final class ProbeView: UIView {
        var onAttach: (@MainActor (UIView) -> Void)?

        override func didMoveToWindow() {
            super.didMoveToWindow()
            onAttach?(self)
        }

        override func layoutSubviews() {
            super.layoutSubviews()
            onAttach?(self)
        }
    }

    func makeUIView(context: Context) -> ProbeView {
        let view = ProbeView()
        view.isUserInteractionEnabled = false
        view.isAccessibilityElement = false
        view.onAttach = onAttach
        trace.probe = view
        return view
    }

    func updateUIView(_ uiView: ProbeView, context: Context) {
        uiView.onAttach = onAttach
        trace.probe = uiView
        onAttach?(uiView)
    }
}

/// An invisible view behind a message row, so `ChatListController` knows where the message is.
struct RowProbe: UIViewRepresentable {
    let controller: ChatListController
    let id: String

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.isUserInteractionEnabled = false
        view.isAccessibilityElement = false
        controller.register(row: view, id: id)
        return view
    }

    func updateUIView(_ uiView: UIView, context: Context) {
        controller.register(row: uiView, id: id)
    }
}
