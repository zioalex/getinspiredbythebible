import Foundation
import Observation

/// Length of the rethink window after a thumb is tapped (same 10 s as Android and the web).
let feedbackRethinkSeconds: TimeInterval = 10

/// The rating controls of one assistant answer. Mirrors Android `FeedbackControls.kt` (BITB-042):
///
/// - Tapping a thumb does not send. It starts a "rethink" window (`feedbackRethinkSeconds`) with
///   Undo; the rating is sent when the window elapses.
/// - Opening the comment pauses the countdown and leaves an explicit Send, so there is exactly one
///   request per rating, never "rating now, comment later".
/// - A failed send keeps the selection and the typed text and offers Retry; nothing is lost.
/// - A recorded rating locks the controls.
///
/// The countdown is driven by a cancellable task and an injectable `sleeper`, never by the
/// progress bar's animation, so reduced-motion settings cannot skip the window.
@MainActor
@Observable
final class FeedbackViewModel {
    enum Phase: Equatable {
        case idle
        /// A thumb is chosen; the countdown runs, or is paused while `isCommentOpen`.
        case pending(FeedbackRating)
        /// The one request is in flight.
        case sending(FeedbackRating)
        /// The request failed; the selection and text are kept for Retry.
        case failed(FeedbackRating)
        /// The server recorded it; the controls are locked.
        case recorded(FeedbackRating)
    }

    private(set) var phase: Phase
    /// Bound to the comment field.
    var comment = ""
    private(set) var reason: FeedbackReason?
    /// True once the comment was opened (or after a failure): the countdown is not running.
    private(set) var isCommentOpen = false
    /// Start and end of the running countdown; drives the progress bar. nil while paused or idle.
    private(set) var countdownRange: ClosedRange<Date>?

    @ObservationIgnored private let rethinkSeconds: TimeInterval
    @ObservationIgnored private let sleeper: (TimeInterval) async throws -> Void
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let submit: (FeedbackSubmission) async throws -> Void
    @ObservationIgnored private(set) var countdownTask: Task<Void, Never>?
    @ObservationIgnored private(set) var sendTask: Task<Void, Never>?

    init(
        recorded: FeedbackRating? = nil,
        rethinkSeconds: TimeInterval = feedbackRethinkSeconds,
        sleeper: @escaping (TimeInterval) async throws -> Void = { seconds in
            try await Task.sleep(nanoseconds: UInt64(max(0, seconds) * 1_000_000_000))
        },
        now: @escaping () -> Date = { Date() },
        submit: @escaping (FeedbackSubmission) async throws -> Void
    ) {
        self.phase = recorded.map { Phase.recorded($0) } ?? Phase.idle
        self.rethinkSeconds = rethinkSeconds
        self.sleeper = sleeper
        self.now = now
        self.submit = submit
    }

    // MARK: Derived state

    /// The thumb to show as chosen, in any phase but idle.
    var selectedRating: FeedbackRating? {
        switch phase {
        case .idle:
            return nil
        case .pending(let rating), .sending(let rating), .failed(let rating), .recorded(let rating):
            return rating
        }
    }

    var isRecorded: Bool {
        if case .recorded = phase { return true }
        return false
    }

    var isSending: Bool {
        if case .sending = phase { return true }
        return false
    }

    var hasFailed: Bool {
        if case .failed = phase { return true }
        return false
    }

    /// The comment / reason / Undo / Send panel is visible.
    var isPanelVisible: Bool {
        switch phase {
        case .pending, .sending, .failed:
            return true
        case .idle, .recorded:
            return false
        }
    }

    /// The countdown bar is visible: counting down, not paused by the comment.
    var isCountingDown: Bool {
        if case .pending = phase { return !isCommentOpen }
        return false
    }

    /// The maintainer notice and reason chips belong to a thumbs-down.
    var showsNegativeExtras: Bool {
        return selectedRating == .negative && isPanelVisible
    }

    // MARK: Actions

    /// A tap on a thumb: starts the window, switches the thumb, or undoes when tapped again.
    func tapThumb(_ rating: FeedbackRating) {
        switch phase {
        case .recorded, .sending:
            return
        case .pending(let current), .failed(let current):
            if current == rating {
                undo()
            } else {
                start(rating)
            }
        case .idle:
            start(rating)
        }
    }

    /// The comment field got focus: pause the countdown so nobody is cut off mid-sentence.
    func openComment() {
        guard case .pending = phase, !isCommentOpen else { return }
        isCommentOpen = true
        cancelCountdown()
    }

    /// Chip tap: selects the reason, or clears it when tapped again. Thumbs-down only.
    func toggleReason(_ value: FeedbackReason) {
        guard showsNegativeExtras, !isSending else { return }
        reason = (reason == value) ? nil : value
    }

    /// Undo (also the cancel of a failed attempt): nothing is sent, the controls reset.
    func undo() {
        switch phase {
        case .pending, .failed:
            reset()
        case .idle, .sending, .recorded:
            return
        }
    }

    /// The explicit Send (and Retry after a failure): sends now instead of waiting.
    func sendNow() {
        commit()
    }

    /// Stops a running countdown (the conversation was switched away): nothing more is sent on its
    /// own. A request already in flight is left to finish, so a rating the server is about to
    /// record is not lost; its owner stores the result against the conversation it captured.
    func cancelAll() {
        cancelCountdown()
    }

    // MARK: Internals

    private func start(_ rating: FeedbackRating) {
        cancelCountdown()
        comment = ""
        reason = nil
        isCommentOpen = false
        phase = .pending(rating)
        beginCountdown()
    }

    private func reset() {
        cancelCountdown()
        comment = ""
        reason = nil
        isCommentOpen = false
        phase = .idle
    }

    private func beginCountdown() {
        let start = now()
        countdownRange = start...start.addingTimeInterval(max(0, rethinkSeconds))
        let seconds = rethinkSeconds
        countdownTask = Task { [weak self] in
            guard let sleeper = self?.sleeper else { return }
            do {
                try await sleeper(seconds)
            } catch {
                return
            }
            if Task.isCancelled { return }
            self?.countdownElapsed()
        }
    }

    private func cancelCountdown() {
        countdownTask?.cancel()
        countdownTask = nil
        countdownRange = nil
    }

    private func countdownElapsed() {
        guard case .pending = phase, !isCommentOpen else { return }
        commit()
    }

    /// The single place a request starts. Only `pending` and `failed` can reach `sending`, and
    /// `sending` is entered synchronously, so a second tap can never start a second request.
    private func commit() {
        let rating: FeedbackRating
        switch phase {
        case .pending(let current), .failed(let current):
            rating = current
        case .idle, .sending, .recorded:
            return
        }
        cancelCountdown()
        isCommentOpen = false
        phase = .sending(rating)
        let submission = FeedbackSubmission(
            rating: rating,
            comment: comment.trimmingCharacters(in: .whitespacesAndNewlines),
            reason: rating == .negative ? reason : nil
        )
        sendTask = Task { [weak self] in
            guard let self = self else { return }
            do {
                try await self.submit(submission)
                self.finish(rating, succeeded: true)
            } catch {
                self.finish(rating, succeeded: false)
            }
        }
    }

    private func finish(_ rating: FeedbackRating, succeeded: Bool) {
        guard phase == .sending(rating) else { return }
        if succeeded {
            comment = ""
            reason = nil
            isCommentOpen = false
            phase = .recorded(rating)
        } else {
            // Keep the selection, the reason and the typed text; the countdown does not restart.
            isCommentOpen = true
            phase = .failed(rating)
        }
    }
}
