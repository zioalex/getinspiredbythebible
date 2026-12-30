import Foundation

/// When streamed text may be shown (BITB-558). The first text is shown at once; after that every
/// publish waits a full interval, so events that queued up behind a slow render are shown together.
/// Time since the last publish does not matter: a render longer than the interval would otherwise
/// let each queued event through on its own.
struct PublishThrottle: Equatable {
    enum Decision: Equatable {
        case publishNow
        /// Publish after this many seconds.
        case schedule(TimeInterval)
        /// A publish is already scheduled.
        case wait
    }

    let interval: TimeInterval
    private var hasShownText = false
    private var isScheduled = false

    init(interval: TimeInterval) {
        self.interval = interval
    }

    mutating func offer() -> Decision {
        if isScheduled { return .wait }
        guard hasShownText else { return .publishNow }
        isScheduled = true
        return .schedule(interval)
    }

    /// `text` is false when nothing visible was shown, so the first text is still shown at once.
    mutating func published(text: Bool) {
        isScheduled = false
        if text { hasShownText = true }
    }
}

/// Shows a streaming reply's latest text, throttled, with a trailing publish so a stalled stream
/// still shows everything it sent. One per reply.
@MainActor
final class StreamPublisher {
    private var throttle: PublishThrottle
    private var pending: (hasText: Bool, publish: @MainActor () -> Void)?
    private var timer: Task<Void, Never>?

    init(interval: TimeInterval) {
        self.throttle = PublishThrottle(interval: interval)
    }

    /// `publish` replaces any publish that has not run yet.
    func offer(hasText: Bool, publish: @escaping @MainActor () -> Void) {
        pending = (hasText: hasText, publish: publish)
        switch throttle.offer() {
        case .publishNow:
            flush()
        case .schedule(let delay):
            timer = Task { [weak self] in
                try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
                if Task.isCancelled { return }
                self?.flush()
            }
        case .wait:
            break
        }
    }

    /// Runs the waiting publish now.
    func flush() {
        timer?.cancel()
        timer = nil
        let waiting = pending
        pending = nil
        waiting?.publish()
        throttle.published(text: waiting?.hasText == true)
    }

    /// Drops the waiting publish.
    func cancel() {
        timer?.cancel()
        timer = nil
        pending = nil
    }
}
