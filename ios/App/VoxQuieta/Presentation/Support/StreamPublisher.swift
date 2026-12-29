import Foundation

/// When streamed text may be shown again (BITB-558): at most once per `interval`.
struct PublishThrottle: Equatable {
    enum Decision: Equatable {
        case publishNow
        /// Publish after this many seconds.
        case schedule(TimeInterval)
        /// A publish is already scheduled.
        case wait
    }

    let interval: TimeInterval
    private var lastPublished: Date?
    private var isScheduled = false

    init(interval: TimeInterval) {
        self.interval = interval
    }

    mutating func offer(at time: Date) -> Decision {
        guard let last = lastPublished else { return .publishNow }
        // A clock set back must not hold the text for longer than one interval.
        let elapsed = max(0, time.timeIntervalSince(last))
        if elapsed >= interval { return .publishNow }
        if isScheduled { return .wait }
        isScheduled = true
        return .schedule(interval - elapsed)
    }

    /// `time` is nil when nothing visible was shown, so the first text is still shown at once.
    mutating func published(at time: Date?) {
        isScheduled = false
        if let time = time { lastPublished = time }
    }
}

/// Shows a streaming reply's latest text, throttled, with a trailing publish so a stalled stream
/// still shows everything it sent. One per reply.
@MainActor
final class StreamPublisher {
    private var throttle: PublishThrottle
    private let now: () -> Date
    private var pending: (hasText: Bool, publish: @MainActor () -> Void)?
    private var timer: Task<Void, Never>?

    init(interval: TimeInterval, now: @escaping () -> Date) {
        self.throttle = PublishThrottle(interval: interval)
        self.now = now
    }

    /// `publish` replaces any publish that has not run yet.
    func offer(hasText: Bool, publish: @escaping @MainActor () -> Void) {
        pending = (hasText: hasText, publish: publish)
        switch throttle.offer(at: now()) {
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
        throttle.published(at: waiting?.hasText == true ? now() : nil)
    }

    /// Drops the waiting publish.
    func cancel() {
        timer?.cancel()
        timer = nil
        pending = nil
    }
}
