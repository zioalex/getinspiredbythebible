import XCTest
@testable import VoxQuieta

/// The rethink-window state machine (BITB-042 / BITB-429 P2). The countdown uses an injected
/// sleeper, so these tests never wait for ten real seconds.
@MainActor
final class FeedbackViewModelTests: XCTestCase {
    private final class Sent {
        var submissions: [FeedbackSubmission] = []
        var failuresLeft = 0
    }

    /// Returns at once: the rethink window elapses as soon as the task runs.
    private let immediate: (TimeInterval) async throws -> Void = { _ in }
    /// Never returns until cancelled: the rethink window never elapses.
    private let hanging: (TimeInterval) async throws -> Void = { _ in
        try await Task.sleep(nanoseconds: 60_000_000_000)
    }

    private func makeModel(
        sent: Sent,
        recorded: FeedbackRating? = nil,
        sleeper: @escaping (TimeInterval) async throws -> Void
    ) -> FeedbackViewModel {
        return FeedbackViewModel(recorded: recorded, sleeper: sleeper, submit: { submission in
            sent.submissions.append(submission)
            if sent.failuresLeft > 0 {
                sent.failuresLeft -= 1
                throw URLError(.notConnectedToInternet)
            }
        })
    }

    func testTheRethinkWindowIsTenSeconds() {
        XCTAssertEqual(feedbackRethinkSeconds, 10)
    }

    func testTappingAThumbStartsTheWindowAndSendsNothingYet() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: hanging)
        model.tapThumb(.positive)
        XCTAssertEqual(model.phase, .pending(.positive))
        XCTAssertTrue(model.isCountingDown)
        XCTAssertNotNil(model.countdownRange)
        XCTAssertTrue(model.isPanelVisible)
        XCTAssertTrue(sent.submissions.isEmpty)
        model.cancelAll()
    }

    func testTheRatingIsSentOnceWhenTheWindowElapses() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.positive)
        await model.countdownTask?.value
        await model.sendTask?.value
        XCTAssertEqual(model.phase, .recorded(.positive))
        XCTAssertEqual(sent.submissions, [FeedbackSubmission(rating: .positive, comment: "", reason: nil)])
        XCTAssertTrue(model.isRecorded)
        XCTAssertFalse(model.isPanelVisible)
    }

    func testUndoCancelsTheRatingAndNothingIsSent() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: hanging)
        model.tapThumb(.negative)
        model.undo()
        XCTAssertEqual(model.phase, .idle)
        XCTAssertNil(model.countdownRange)
        XCTAssertFalse(model.isPanelVisible)
        XCTAssertTrue(sent.submissions.isEmpty)
    }

    func testTappingTheSameThumbAgainUndoes() {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: hanging)
        model.tapThumb(.positive)
        model.tapThumb(.positive)
        XCTAssertEqual(model.phase, .idle)
        XCTAssertTrue(sent.submissions.isEmpty)
    }

    func testSwitchingThumbRestartsTheWindowForTheNewRating() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: hanging)
        model.tapThumb(.positive)
        model.comment = "typed"
        model.tapThumb(.negative)
        XCTAssertEqual(model.phase, .pending(.negative))
        XCTAssertEqual(model.comment, "", "a new choice starts clean")
        XCTAssertNil(model.reason)
        XCTAssertTrue(model.isCountingDown)
        XCTAssertTrue(sent.submissions.isEmpty)
        model.cancelAll()
    }

    func testOpeningTheCommentPausesTheCountdownSoNothingIsSentOnItsOwn() async {
        let sent = Sent()
        // The sleeper would return at once, but a paused countdown must not run at all.
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.positive)
        let countdown = model.countdownTask
        model.openComment()
        await countdown?.value
        XCTAssertTrue(model.isCommentOpen)
        XCTAssertFalse(model.isCountingDown)
        XCTAssertNil(model.countdownRange)
        XCTAssertEqual(model.phase, .pending(.positive))
        XCTAssertTrue(sent.submissions.isEmpty)
    }

    func testExplicitSendAfterOpeningTheCommentSendsExactlyOneRequestWithTheComment() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.negative)
        let countdown = model.countdownTask
        model.openComment()
        model.comment = "  The verse was wrong.  "
        model.toggleReason(.wrongVerse)
        model.sendNow()
        model.sendNow()
        model.tapThumb(.positive)
        await model.sendTask?.value
        await countdown?.value
        XCTAssertEqual(sent.submissions.count, 1, "one request per rating")
        XCTAssertEqual(
            sent.submissions.first,
            FeedbackSubmission(rating: .negative, comment: "The verse was wrong.", reason: .wrongVerse)
        )
        XCTAssertEqual(model.phase, .recorded(.negative))
    }

    func testReasonChipsAndMaintainerNoticeBelongToThumbsDownOnly() {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: hanging)
        model.tapThumb(.positive)
        XCTAssertFalse(model.showsNegativeExtras)
        model.toggleReason(.tone)
        XCTAssertNil(model.reason)

        model.tapThumb(.negative)
        XCTAssertTrue(model.showsNegativeExtras)
        model.toggleReason(.tone)
        XCTAssertEqual(model.reason, .tone)
        model.toggleReason(.other)
        XCTAssertEqual(model.reason, .other)
        model.toggleReason(.other)
        XCTAssertNil(model.reason)
        XCTAssertEqual(FeedbackReason.allCases.map { $0.rawValue }, ["inaccurate", "unhelpful", "wrong_verse", "tone", "other"])
        model.cancelAll()
    }

    func testAThumbsUpNeverSendsAReason() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.positive)
        model.toggleReason(.tone)
        await model.countdownTask?.value
        await model.sendTask?.value
        XCTAssertNil(sent.submissions.first?.reason)
    }

    func testAFailedSendKeepsTheSelectionAndOffersRetry() async {
        let sent = Sent()
        sent.failuresLeft = 1
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.negative)
        model.toggleReason(.unhelpful)
        await model.countdownTask?.value
        await model.sendTask?.value

        XCTAssertEqual(model.phase, .failed(.negative))
        XCTAssertEqual(model.selectedRating, .negative, "the choice is never lost")
        XCTAssertEqual(model.reason, .unhelpful)
        XCTAssertTrue(model.hasFailed)
        XCTAssertTrue(model.isPanelVisible)
        XCTAssertFalse(model.isCountingDown, "a failure does not restart the countdown")
        XCTAssertEqual(sent.submissions.count, 1)

        model.sendNow()
        await model.sendTask?.value
        XCTAssertEqual(model.phase, .recorded(.negative))
        XCTAssertEqual(sent.submissions.count, 2)
        XCTAssertEqual(sent.submissions[1].reason, .unhelpful)
    }

    func testAFailedSendCanBeUndoneWithoutSendingAgain() async {
        let sent = Sent()
        sent.failuresLeft = 1
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.positive)
        await model.countdownTask?.value
        await model.sendTask?.value
        XCTAssertEqual(model.phase, .failed(.positive))
        model.undo()
        XCTAssertEqual(model.phase, .idle)
        XCTAssertEqual(sent.submissions.count, 1)
    }

    func testARecordedRatingLocksTheControls() async {
        let sent = Sent()
        let model = makeModel(sent: sent, recorded: .positive, sleeper: immediate)
        XCTAssertEqual(model.phase, .recorded(.positive))
        XCTAssertEqual(model.selectedRating, .positive)
        model.tapThumb(.negative)
        model.sendNow()
        model.undo()
        XCTAssertEqual(model.phase, .recorded(.positive))
        XCTAssertTrue(sent.submissions.isEmpty)
    }

    func testThumbsAreIgnoredWhileTheRequestIsInFlight() async {
        let sent = Sent()
        let gate = AsyncStream<Void>.makeStream()
        let model = FeedbackViewModel(sleeper: immediate, submit: { submission in
            sent.submissions.append(submission)
            for await _ in gate.stream { break }
        })
        model.tapThumb(.positive)
        await model.countdownTask?.value
        await Task.yield()
        XCTAssertEqual(model.phase, .sending(.positive))
        model.tapThumb(.negative)
        model.undo()
        model.sendNow()
        XCTAssertEqual(model.phase, .sending(.positive))
        gate.continuation.yield(())
        await model.sendTask?.value
        XCTAssertEqual(model.phase, .recorded(.positive))
        XCTAssertEqual(sent.submissions.count, 1)
    }

    func testCancelAllStopsAPendingRating() async {
        let sent = Sent()
        let model = makeModel(sent: sent, sleeper: immediate)
        model.tapThumb(.positive)
        let countdown = model.countdownTask
        model.cancelAll()
        await countdown?.value
        XCTAssertTrue(sent.submissions.isEmpty)
    }
}
