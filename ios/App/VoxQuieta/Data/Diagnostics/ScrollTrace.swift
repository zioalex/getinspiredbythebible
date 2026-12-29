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
    private var rows: Set<Int> = []
    private var lastDrag = Date.distantPast
    private var lastStreaming = Date.distantPast
    private var sawText = false

    init(log: DiagnosticLog = DiagnosticLog.shared, now: @escaping () -> Date = { Date() }, settleSeconds: Double = 0.6) {
        self.log = log
        self.now = now
        self.settleSeconds = settleSeconds
    }

    func rowAppeared(_ index: Int) { rows.insert(index) }
    func rowDisappeared(_ index: Int) { rows.remove(index) }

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
        var view = probe?.superview
        while let current = view, !(current is UIScrollView) {
            view = current.superview
        }
        return view as? UIScrollView
    }

    /// "end" is how far the list is past its last position (negative: above it).
    private func record(_ event: String, messages: Int) {
        var line = "scroll \(event):"
        if let list = scrollView {
            let last = list.contentSize.height + list.adjustedContentInset.bottom - list.bounds.height
            line += " y \(Int(list.contentOffset.y)) of \(Int(list.contentSize.height))"
            line += " view \(Int(list.bounds.height)) top \(Int(list.adjustedContentInset.top))"
            line += " end \(Int(list.contentOffset.y - last))"
        } else {
            line += " no list"
        }
        line += " rows \(rows.count) from \(rows.min() ?? -1) to \(rows.max() ?? -1) msgs \(messages)"
        log.record(.info, .chat, line)
    }
}

/// An invisible view in the list's content that lets `ScrollTrace` find the scroll view.
struct ScrollViewProbe: UIViewRepresentable {
    let trace: ScrollTrace

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.isUserInteractionEnabled = false
        view.isAccessibilityElement = false
        trace.probe = view
        return view
    }

    func updateUIView(_ uiView: UIView, context: Context) {
        trace.probe = uiView
    }
}
