import XCTest
import VoxQuietaCore
@testable import VoxQuieta

@MainActor
final class ChatViewModelTests: XCTestCase {
    private struct Harness {
        let model: ChatViewModel
        let api: FakeChatAPI
        let store: SwiftDataConversationStore
        let preferences: AppPreferences
    }

    private func makeHarness(
        scripts: [FakeChatAPI.Script] = [],
        max: Int = 10,
        store: SwiftDataConversationStore? = nil,
        preferences: AppPreferences? = nil
    ) throws -> Harness {
        let api = FakeChatAPI(scripts: scripts)
        let resolvedStore = try store ?? TestSupport.makeStore()
        let resolvedPreferences = preferences ?? TestSupport.makePreferences(max: max)
        let model = ChatViewModel(api: api, store: resolvedStore, preferences: resolvedPreferences, finalizeRetryDelay: 0)
        return Harness(model: model, api: api, store: resolvedStore, preferences: resolvedPreferences)
    }

    // MARK: Streaming

    func testHappyPathStreamsMetadataContentCompletionIntoTheMessage() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)])
        await harness.model.perform("Who loved the world?")

        let messages = harness.model.messages
        XCTAssertEqual(messages.count, 2)
        XCTAssertEqual(messages[0].role, .user)
        XCTAssertEqual(messages[0].content, "Who loved the world?")
        XCTAssertEqual(messages[1].role, .assistant)
        XCTAssertEqual(messages[1].content, "God loved the world (John 3:16).")
        XCTAssertFalse(messages[1].isStreaming)
        XCTAssertFalse(messages[1].isInterrupted)
        XCTAssertEqual(messages[1].followUps, ["What is love?"])
        XCTAssertFalse(harness.model.isStreaming)
        XCTAssertNil(harness.model.errorMessage)
        XCTAssertEqual(harness.preferences.interactionCount, 1)
    }

    func testCompletionAttachesCitationSpansToTheMessage() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)])
        await harness.model.perform("Who loved the world?")

        let spans = harness.model.messages[1].citations
        XCTAssertEqual(spans.count, 1)
        XCTAssertEqual(spans[0].text, "John 3:16")
        XCTAssertEqual(spans[0].book, "John")
        XCTAssertEqual(spans[0].chapter, 3)
        XCTAssertEqual(spans[0].verse, 16)
    }

    func testRequestCarriesSessionLanguageAndOmitsEmptyTranslation() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)])
        await harness.model.perform("Hello")

        let request = try XCTUnwrap(harness.api.requests.first)
        XCTAssertEqual(request.message, "Hello")
        XCTAssertEqual(request.sessionId, harness.preferences.currentSessionId())
        XCTAssertEqual(request.language, "en")
        XCTAssertNil(request.preferredTranslation)
        XCTAssertTrue(request.supportsCrisisCard)
        XCTAssertTrue(request.conversationHistory.isEmpty)
    }

    func testSelectedTranslationIsSent() async throws {
        let preferences = TestSupport.makePreferences()
        preferences.setPreferredTranslation("kjv")
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], preferences: preferences)
        await harness.model.perform("Hello")
        XCTAssertEqual(harness.api.requests.first?.preferredTranslation, "kjv")
    }

    func testSecondTurnSendsTheFirstTurnAsHistory() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        await harness.model.perform("First")
        await harness.model.perform("Second")

        XCTAssertEqual(harness.api.requests.count, 2)
        let history = harness.api.requests[1].conversationHistory
        XCTAssertEqual(history.map { $0.role }, ["user", "assistant"])
        XCTAssertEqual(history.map { $0.content }, ["First", "God loved the world (John 3:16)."])
    }

    func testBlankInputIsIgnored() async throws {
        let harness = try makeHarness()
        await harness.model.perform("   \n ")
        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertTrue(harness.api.requests.isEmpty)
    }

    func testStreamWithoutCompletionIsFinalizedByTheServer() async throws {
        let api = FakeChatAPI(scripts: [.lines([TestSupport.metadataLine, TestSupport.contentLine("Peace be with you")])])
        api.finalizeResult = FinalizeResult(correctedMessage: "Peace be with you.", followUps: ["More?"])
        let model = ChatViewModel(api: api, store: try TestSupport.makeStore(), preferences: TestSupport.makePreferences(), finalizeRetryDelay: 0)
        await model.perform("Greet me")

        XCTAssertEqual(api.finalizeRequests.count, 1)
        XCTAssertEqual(api.finalizeRequests[0].reason, "eof")
        XCTAssertEqual(api.finalizeRequests[0].assistantText, "Peace be with you")
        XCTAssertEqual(api.finalizeRequests[0].messageId, "msg-1")
        XCTAssertEqual(api.finalizeRequests[0].platform, "ios")
        XCTAssertEqual(FinalizeRequest.serverPlatform, "ios")
        XCTAssertEqual(model.messages[1].content, "Peace be with you.")
        XCTAssertEqual(model.messages[1].followUps, ["More?"])
    }

    // MARK: Errors

    func testErrorEventWithNoTextShowsTheErrorAndDropsThePlaceholder() async throws {
        let errorLine = #"data: {"type":"error","error":"The model is busy","error_code":"busy"}"#
        let harness = try makeHarness(scripts: [.lines([TestSupport.metadataLine, errorLine])])
        await harness.model.perform("Hello")

        XCTAssertEqual(harness.model.errorMessage, "The model is busy")
        XCTAssertEqual(harness.model.messages.count, 1)
        XCTAssertEqual(harness.model.messages[0].role, .user)
        XCTAssertFalse(harness.model.isStreaming)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
    }

    func testForbiddenResponseShowsVerificationMessage() async throws {
        let harness = try makeHarness(scripts: [.failure(APIError.http(status: 403, body: ""))])
        await harness.model.perform("Hello")
        XCTAssertEqual(harness.model.errorMessage, L10n.errorVerification)
        XCTAssertEqual(harness.model.messages.count, 1)
    }

    func testOfflineErrorShowsOfflineMessage() async throws {
        let harness = try makeHarness(scripts: [.failure(URLError(.notConnectedToInternet))])
        await harness.model.perform("Hello")
        XCTAssertEqual(harness.model.errorMessage, L10n.errorOffline)
    }

    func testUnconfiguredBuildShowsGenericErrorWithoutCrashing() async throws {
        let model = ChatViewModel(api: UnconfiguredAPI(), store: try TestSupport.makeStore(), preferences: TestSupport.makePreferences())
        await model.perform("Hello")
        XCTAssertEqual(model.errorMessage, L10n.errorGeneric)
        XCTAssertFalse(model.isStreaming)
    }

    func testClassifyMapsOtherRateLimitAndServerErrorsToTheServerMessage() {
        XCTAssertEqual(ChatViewModel.classify(APIError.http(status: 429, body: "{}")), .message(L10n.errorServer))
        XCTAssertEqual(ChatViewModel.classify(APIError.http(status: 503, body: "")), .message(L10n.errorServer))
        XCTAssertEqual(ChatViewModel.classify(APIError.http(status: 403, body: "")), .message(L10n.errorVerification))
    }

    // MARK: Session limit (BITB-023)

    func testReachingTheSessionLimitShowsTheBreakMessageAndBlocksSends() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)], max: 2)
        await harness.model.perform("One")
        XCTAssertFalse(harness.model.isSessionLimitReached)
        await harness.model.perform("Two")

        XCTAssertTrue(harness.model.isSessionLimitReached)
        let last = try XCTUnwrap(harness.model.messages.last)
        XCTAssertEqual(last.kind, .normal, "the notice is in the banner, not in the thread")
        XCTAssertEqual(last.role, .assistant)
        XCTAssertEqual(harness.model.sessionLimitNotice, L10n.sessionLimit(2))

        harness.model.inputText = "Three"
        XCTAssertFalse(harness.model.canSend)
        let countBefore = harness.model.messages.count
        await harness.model.perform("Three")
        XCTAssertEqual(harness.api.requests.count, 2, "no request once the limit is reached")
        XCTAssertEqual(harness.model.messages.count, countBefore)
    }

    func testTheLimitSurvivesAColdStart() async throws {
        let defaults = TestSupport.makeDefaults()
        let preferences = TestSupport.makePreferences(max: 1, defaults: defaults)
        let first = try makeHarness(scripts: [.lines(TestSupport.johnLines)], preferences: preferences)
        await first.model.perform("One")
        XCTAssertTrue(first.model.isSessionLimitReached)

        let reopened = ChatViewModel(
            api: FakeChatAPI(),
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(max: 1, defaults: defaults)
        )
        XCTAssertTrue(reopened.isSessionLimitReached)
    }

    func testServerSessionLimitResponseTriggersTheBreakMessage() async throws {
        let body = #"{"detail":{"error":"session_lifetime_limit"}}"#
        let harness = try makeHarness(scripts: [.failure(APIError.http(status: 429, body: body))], max: 5)
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.model.isSessionLimitReached)
        XCTAssertEqual(harness.model.messages.last?.role, .user)
        XCTAssertEqual(harness.model.sessionLimitNotice, L10n.sessionLimit(5))
    }

    func testNewChatResetsTheSessionAndClearsTheThread() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], max: 1)
        await harness.model.perform("One")
        XCTAssertTrue(harness.model.isSessionLimitReached)
        let oldSession = harness.preferences.currentSessionId()

        harness.model.startNewChat()

        XCTAssertFalse(harness.model.isSessionLimitReached)
        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertNil(harness.model.currentConversationId)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
        XCTAssertNotEqual(harness.preferences.currentSessionId(), oldSession)
        harness.model.inputText = "Again"
        XCTAssertTrue(harness.model.canSend)
    }

    func testContinueSessionKeepsTheThreadButResetsTheCount() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], max: 1)
        await harness.model.perform("One")
        let messageCount = harness.model.messages.count

        harness.model.continueSession()

        XCTAssertFalse(harness.model.isSessionLimitReached)
        XCTAssertEqual(harness.model.messages.count, messageCount)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
    }

    // MARK: Session expiry and server limit (BITB-471)

    func testTheLimitUnlocksAfterAnHourWithoutARestart() async throws {
        let clock = TestClock()
        let preferences = TestSupport.makePreferences(max: 1, clock: clock)
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], preferences: preferences)
        await harness.model.perform("One")
        let session = preferences.currentSessionId()

        clock.advance(AppPreferences.sessionExpiry - 1)
        harness.model.refreshSessionState()
        XCTAssertTrue(harness.model.isSessionLimitReached)

        clock.advance(1)
        harness.model.refreshSessionState()
        XCTAssertFalse(harness.model.isSessionLimitReached)
        XCTAssertEqual(preferences.interactionCount, 0)
        XCTAssertNotEqual(preferences.currentSessionId(), session)
    }

    func testSendingAfterAnHourStartsANewSessionBeforeTheLimitCheck() async throws {
        let clock = TestClock()
        let preferences = TestSupport.makePreferences(max: 1, clock: clock)
        let harness = try makeHarness(
            scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)],
            preferences: preferences
        )
        await harness.model.perform("One")
        clock.advance(AppPreferences.sessionExpiry)

        await harness.model.perform("Two")

        XCTAssertEqual(harness.api.requests.count, 2)
        XCTAssertNotEqual(harness.api.requests[1].sessionId, harness.api.requests[0].sessionId)
        XCTAssertEqual(preferences.interactionCount, 1)
    }

    func testAStaleCountIsDroppedAtAppStart() throws {
        let defaults = TestSupport.makeDefaults()
        defaults.set(10, forKey: AppPreferences.Keys.interactionCount)
        let harness = try makeHarness(preferences: TestSupport.makePreferences(defaults: defaults))

        XCTAssertFalse(harness.model.isSessionLimitReached)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
    }

    func testTheServerLimitReplacesTheDefault() async throws {
        let harness = try makeHarness()
        harness.preferences.setInteractionCount(5)
        harness.api.configResult = .success(ServerConfig(chat: .init(sessionMaxRequests: 5)))

        await harness.model.loadServerLimit()

        XCTAssertEqual(harness.preferences.sessionMaxRequests, 5)
        XCTAssertTrue(harness.model.isSessionLimitReached)
    }

    func testAFailedOrInvalidConfigKeepsTheDefaultLimit() async throws {
        let harness = try makeHarness()
        await harness.model.loadServerLimit()
        XCTAssertEqual(harness.preferences.sessionMaxRequests, 10)

        harness.api.configResult = .success(ServerConfig(chat: .init(sessionMaxRequests: 0)))
        await harness.model.loadServerLimit()
        XCTAssertEqual(harness.preferences.sessionMaxRequests, 10)

        harness.api.configResult = .success(ServerConfig(chat: nil))
        await harness.model.loadServerLimit()
        XCTAssertEqual(harness.preferences.sessionMaxRequests, 10)
    }

    // MARK: Persistence

    func testFinishedMessagesArePersistedWithTheirCitationsAndReloadable() async throws {
        let store = try TestSupport.makeStore()
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], store: store)
        await harness.model.perform("Who loved the world?")
        let conversationId = try XCTUnwrap(harness.model.currentConversationId)

        let reopened = ChatViewModel(api: FakeChatAPI(), store: store, preferences: TestSupport.makePreferences())
        reopened.loadConversation(id: conversationId)

        XCTAssertEqual(reopened.messages.count, 2)
        XCTAssertEqual(reopened.messages[1].content, "God loved the world (John 3:16).")
        XCTAssertEqual(reopened.messages[1].citations.count, 1)
        XCTAssertEqual(reopened.messages[1].citations[0].verse, 16)
        let summaries = try store.conversations()
        XCTAssertEqual(summaries.map { $0.title }, ["Who loved the world?"])
    }

    func testHistoryHelperSkipsNoticesAndStreamingMessages() {
        let messages = [
            ChatMessage(id: "1", role: .user, content: "Hi"),
            ChatMessage(id: "2", role: .assistant, content: "Hello", kind: .normal),
            ChatMessage(id: "3", role: .assistant, content: "Take a break", kind: .notice),
            ChatMessage(id: "4", role: .assistant, content: "", isStreaming: true),
        ]
        let history = ChatViewModel.history(from: messages)
        XCTAssertEqual(history.map { $0.content }, ["Hi", "Hello"])
    }

    // MARK: Recovery (Android BITB-320 parity)

    private func errorLine(partial: Bool) -> String {
        return #"data: {"type":"error","error":"cut off","error_code":"x","partial":"# + (partial ? "true" : "false") + "}"
    }

    func testErrorEventAfterTextIsRecoveredByFinalizeWithoutAnErrorMessage() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine("Half an answer"), errorLine(partial: false)])])
        harness.api.finalizeResult = FinalizeResult(correctedMessage: "Half an answer.", followUps: ["Next?"])
        await harness.model.perform("Hello")

        XCTAssertEqual(harness.api.finalizeRequests.map { $0.reason }, ["error_event"])
        XCTAssertNil(harness.model.errorMessage)
        XCTAssertEqual(harness.model.messages[1].content, "Half an answer.")
        XCTAssertEqual(harness.model.messages[1].followUps, ["Next?"])
        XCTAssertFalse(harness.model.messages[1].isInterrupted)
    }

    func testPartialErrorEventMarksTheReplyInterruptedEvenWhenFinalizeSucceeds() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine("Half"), errorLine(partial: true)])])
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.model.messages[1].isInterrupted)
        XCTAssertNil(harness.model.errorMessage)
    }

    func testTruncatedFinalizeResultMarksTheReplyInterrupted() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.metadataLine, TestSupport.contentLine("No ending")])])
        harness.api.finalizeResult = FinalizeResult(truncated: true)
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.model.messages[1].isInterrupted)
    }

    func testNetworkErrorAfterTextKeepsTheTextAndFinalizesWithReason() async throws {
        let harness = try makeHarness(scripts: [.linesThenFailure([TestSupport.contentLine("Some text")], URLError(.timedOut))])
        await harness.model.perform("Hello")
        XCTAssertEqual(harness.api.finalizeRequests.map { $0.reason }, ["timeout"])
        XCTAssertEqual(harness.model.messages[1].content, "Some text")
        XCTAssertNil(harness.model.errorMessage)

        let dropped = try makeHarness(scripts: [.linesThenFailure([TestSupport.contentLine("More text")], URLError(.networkConnectionLost))])
        await dropped.model.perform("Hello")
        XCTAssertEqual(dropped.api.finalizeRequests.map { $0.reason }, ["network_error"])
    }

    func testOverlongTextSkipsFinalizeAndStripsTheTrailer() async throws {
        let long = String(repeating: "a", count: ChatViewModel.maxFinalizeAssistantChars + 1) + " <!-- FOLLOWUPS: a|b -->"
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine(long)])])
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
        let reply = harness.model.messages[1]
        XCTAssertFalse(reply.content.contains("FOLLOWUPS"))
        XCTAssertTrue(reply.isInterrupted)
    }

    func testFailedFinalizeRetriesOnceThenStripsTheTrailer() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine("Answer text <!-- FOLLOWUPS: a|b -->")])])
        harness.api.finalizeFailures = 2
        await harness.model.perform("Hello")

        XCTAssertEqual(harness.api.finalizeRequests.count, ChatViewModel.finalizeAttempts)
        XCTAssertEqual(harness.model.messages[1].content, "Answer text")
        XCTAssertTrue(harness.model.messages[1].isInterrupted)
        XCTAssertNil(harness.model.errorMessage)
    }

    func testDoneChunkCountsAsCompletionAndSkipsFinalize() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.doneLine])])
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
        XCTAssertEqual(harness.model.messages[1].content, "Peace.")
        XCTAssertFalse(harness.model.messages[1].isInterrupted)
        XCTAssertEqual(harness.preferences.interactionCount, 1)
    }

    func testPlainFailureAfterTextIsNotRecoveredAndShowsTheError() async throws {
        let harness = try makeHarness(scripts: [.linesThenFailure([TestSupport.contentLine("Text")], APIError.http(status: 500, body: ""))])
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
        XCTAssertEqual(harness.model.errorMessage, L10n.errorServer)
        XCTAssertTrue(harness.model.messages[1].isInterrupted)
    }

    // MARK: History

    func testAFailedTurnIsNotSentBackAsHistory() async throws {
        let harness = try makeHarness(scripts: [
            .failure(APIError.http(status: 403, body: "")),
            .lines(TestSupport.johnLines),
            .lines(TestSupport.johnLines),
        ])
        await harness.model.perform("Lost")
        await harness.model.perform("Second")
        XCTAssertTrue(harness.api.requests[1].conversationHistory.isEmpty, "no dangling user turn")

        await harness.model.perform("Third")
        let history = harness.api.requests[2].conversationHistory
        XCTAssertEqual(history.map { $0.role }, ["user", "assistant"])
        XCTAssertEqual(history.map { $0.content }, ["Second", "God loved the world (John 3:16)."])
    }

    func testAssistantFollowUpsAreEchoedBackInHistory() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        await harness.model.perform("First")
        await harness.model.perform("Second")
        let history = harness.api.requests[1].conversationHistory
        XCTAssertNil(history[0].followUps)
        XCTAssertEqual(history[1].followUps, ["What is love?"])
    }

    // MARK: Races

    private func waitUntil(_ condition: () -> Bool, file: StaticString = #filePath, line: UInt = #line) async {
        for _ in 0..<300 {
            if condition() { return }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTFail("timed out waiting for the condition", file: file, line: line)
    }

    private func events(_ lines: [String]) -> [StreamEvent] {
        return SSEParser.parse(lines: lines)
    }

    func testNewChatMidStreamIsNotTouchedByTheCancelledStream() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let harness = try makeHarness(scripts: [.stream(stream)], max: 5)
        harness.model.inputText = "First"
        harness.model.send()
        await waitUntil { harness.api.requests.count == 1 }
        for event in events([TestSupport.contentLine("Partial")]) {
            continuation.yield(event)
        }
        await waitUntil { harness.model.messages.last?.content == "Partial" }
        let oldConversation = try XCTUnwrap(harness.model.currentConversationId)

        harness.model.startNewChat()
        let newSession = harness.preferences.currentSessionId()
        continuation.finish()
        await harness.model.currentTask?.value

        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertNil(harness.model.currentConversationId)
        XCTAssertFalse(harness.model.isStreaming)
        XCTAssertNil(harness.model.errorMessage)
        XCTAssertEqual(harness.preferences.interactionCount, 0, "the new session's counter is untouched")
        XCTAssertEqual(harness.preferences.currentSessionId(), newSession)
        let saved = try harness.store.messages(conversationId: oldConversation)
        XCTAssertEqual(saved.last?.content, "Partial", "the partial text stays in its own conversation")
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
    }

    func testLoadingAnotherConversationMidStreamKeepsItsMessages() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "other", title: "Other", at: Date())
        try store.save(ChatMessage(id: "o1", role: .user, content: "Earlier question"), conversationId: "other")
        let harness = try makeHarness(scripts: [.stream(stream)], store: store)
        harness.model.inputText = "First"
        harness.model.send()
        await waitUntil { harness.api.requests.count == 1 }

        harness.model.loadConversation(id: "other")
        continuation.yield(events([TestSupport.contentLine("Late text")])[0])
        continuation.finish()
        await harness.model.currentTask?.value

        XCTAssertEqual(harness.model.messages.map { $0.id }, ["o1"])
        XCTAssertEqual(harness.model.currentConversationId, "other")
        XCTAssertFalse(harness.model.isStreaming)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
        XCTAssertEqual(try store.messages(conversationId: "other").map { $0.id }, ["o1"])
    }

    func testDoubleTapStartsOnlyOneRequest() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        harness.model.inputText = "Hi"
        harness.model.send()
        harness.model.send()
        await harness.model.currentTask?.value

        XCTAssertEqual(harness.api.requests.count, 1)
        XCTAssertEqual(harness.model.messages.count, 2)
        XCTAssertEqual(harness.preferences.interactionCount, 1)
    }

    func testScalarCountNotGraphemeCountDecidesWhetherFinalizeIsSkipped() async throws {
        // Each unit is one grapheme cluster made of two scalars (consonant + vowel sign).
        let unit = "\u{0915}\u{093F}"
        let over = String(repeating: unit, count: ChatViewModel.maxFinalizeAssistantChars / 2 + 1)
        XCTAssertLessThanOrEqual(over.count, ChatViewModel.maxFinalizeAssistantChars)
        let skipped = try makeHarness(scripts: [.lines([TestSupport.contentLine(over)])])
        await skipped.model.perform("Hello")
        XCTAssertTrue(skipped.api.finalizeRequests.isEmpty, "over 8000 code points skips finalize")

        let exact = String(repeating: unit, count: ChatViewModel.maxFinalizeAssistantChars / 2)
        let sent = try makeHarness(scripts: [.lines([TestSupport.contentLine(exact)])])
        await sent.model.perform("Hello")
        XCTAssertEqual(sent.api.finalizeRequests.count, 1)
    }

    func testSendQueuedBeforeNewChatDoesNotRunIntoTheNewThread() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        harness.model.inputText = "Queued"
        harness.model.send()
        harness.model.startNewChat()
        await harness.model.currentTask?.value
        XCTAssertTrue(harness.api.requests.isEmpty)
        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertFalse(harness.model.isStreaming)

        harness.model.inputText = "Next"
        harness.model.send()
        await harness.model.currentTask?.value
        XCTAssertEqual(harness.api.requests.count, 1, "the guard flag was released")
    }

    func testSendQueuedBeforeOpeningAConversationDoesNotRunIntoIt() async throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "other", title: "Other", at: Date())
        try store.save(ChatMessage(id: "o1", role: .user, content: "Earlier"), conversationId: "other")
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)], store: store)
        harness.model.inputText = "Queued"
        harness.model.send()
        harness.model.loadConversation(id: "other")
        await harness.model.currentTask?.value
        XCTAssertTrue(harness.api.requests.isEmpty)
        XCTAssertEqual(harness.model.messages.map { $0.id }, ["o1"])
    }

    func testAbandonedPartialTextIsSavedWithoutItsTrailer() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let harness = try makeHarness(scripts: [.stream(stream)])
        harness.model.inputText = "First"
        harness.model.send()
        await waitUntil { harness.api.requests.count == 1 }
        continuation.yield(events([TestSupport.contentLine("Partial <!-- FOLLOWUPS: a|")])[0])
        await waitUntil { harness.model.messages.last?.content.hasPrefix("Partial") == true }
        let conversation = try XCTUnwrap(harness.model.currentConversationId)

        harness.model.startNewChat()
        continuation.finish()
        await harness.model.currentTask?.value

        let saved = try harness.store.messages(conversationId: conversation)
        XCTAssertEqual(saved.last?.content, "Partial")
    }
}
