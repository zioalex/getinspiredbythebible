import Foundation

/// Default injectable sleep: real time.
public func defaultTurnstileSleep(_ seconds: TimeInterval) async {
    let nanoseconds = UInt64(max(0, seconds) * 1_000_000_000)
    try? await Task.sleep(nanoseconds: nanoseconds)
}

/// Holds the current Turnstile token and lets callers wait for one with a timeout.
/// Mirrors Android `TurnstileManager.kt`. The WKWebView host calls `receive(token:)`,
/// `expire()` and `fail()`; `onReset` is invoked from `reset()` so the host can re-render
/// the widget. The sleep is injectable so tests never wait in real time.
public actor TurnstileTokenStore: TurnstileTokenProvider {
    private var token: String?
    private var errored = false
    private var waiters: [Int: CheckedContinuation<String?, Never>] = [:]
    private var timeouts: [Int: Task<Void, Never>] = [:]
    private var nextId = 0
    private let sleeper: @Sendable (TimeInterval) async -> Void
    private let resetHandler: @Sendable () async -> Void

    public init(
        sleep: @escaping @Sendable (TimeInterval) async -> Void = { await defaultTurnstileSleep($0) },
        onReset: @escaping @Sendable () async -> Void = {}
    ) {
        self.sleeper = sleep
        self.resetHandler = onReset
    }

    // MARK: Called by the widget host

    public func receive(token newToken: String) {
        token = newToken
        errored = false
        let pending = Array(waiters.keys)
        for id in pending {
            finishWaiter(id, with: newToken)
        }
    }

    public func expire() {
        token = nil
    }

    public func fail() {
        token = nil
        errored = true
    }

    // MARK: TurnstileTokenProvider

    public func hasError() async -> Bool {
        return errored
    }

    public func reset() async {
        token = nil
        await resetHandler()
    }

    public func requestToken(timeoutSeconds: TimeInterval) async -> String? {
        if let current = token {
            return current
        }
        nextId += 1
        let id = nextId
        let sleeper = self.sleeper
        timeouts[id] = Task { [weak self] in
            await sleeper(timeoutSeconds)
            if Task.isCancelled { return }
            await self?.timedOut(id)
        }
        return await withCheckedContinuation { (continuation: CheckedContinuation<String?, Never>) in
            self.waiters[id] = continuation
        }
    }

    // MARK: Internals

    /// Number of callers currently waiting for a token (used by tests).
    var pendingWaiterCount: Int {
        return waiters.count
    }

    private func timedOut(_ id: Int) {
        finishWaiter(id, with: nil)
    }

    private func finishWaiter(_ id: Int, with value: String?) {
        timeouts[id]?.cancel()
        timeouts[id] = nil
        if let continuation = waiters.removeValue(forKey: id) {
            continuation.resume(returning: value)
        }
    }
}
