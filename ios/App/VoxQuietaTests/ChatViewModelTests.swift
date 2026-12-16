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
        let model = ChatViewModel(api: api, store: resolvedStore, preferences: resolvedPreferences)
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
        XCTAssertFalse(request.supportsCrisisCard)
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
        let model = ChatViewModel(api: api, store: try TestSupport.makeStore(), preferences: TestSupport.makePreferences())
        await model.perform("Greet me")

        XCTAssertEqual(api.finalizeRequests.count, 1)
        XCTAssertEqual(api.finalizeRequests[0].reason, "eof")
        XCTAssertEqual(api.finalizeRequests[0].assistantText, "Peace be with you")
        XCTAssertEqual(api.finalizeRequests[0].messageId, "msg-1")
        XCTAssertEqual(api.finalizeRequests[0].platform, "ios")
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

    func testErrorEventAfterPartialTextKeepsTheTextAsInterrupted() async throws {
        let errorLine = #"data: {"type":"error","error":"cut off","error_code":"x","partial":true}"#
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine("Half an answer"), errorLine])])
        await harness.model.perform("Hello")

        XCTAssertEqual(harness.model.messages.count, 2)
        XCTAssertEqual(harness.model.messages[1].content, "Half an answer")
        XCTAssertTrue(harness.model.messages[1].isInterrupted)
        XCTAssertEqual(harness.model.errorMessage, "cut off")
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

    func testUnconfiguredBuildShowsConfigurationMessageWithoutCrashing() async throws {
        let model = ChatViewModel(api: UnconfiguredAPI(), store: try TestSupport.makeStore(), preferences: TestSupport.makePreferences())
        await model.perform("Hello")
        XCTAssertEqual(model.errorMessage, L10n.errorNotConfigured)
        XCTAssertFalse(model.isStreaming)
    }

    // MARK: Session limit (BITB-023)

    func testReachingTheSessionLimitShowsTheBreakMessageAndBlocksSends() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)], max: 2)
        await harness.model.perform("One")
        XCTAssertFalse(harness.model.isSessionLimitReached)
        await harness.model.perform("Two")

        XCTAssertTrue(harness.model.isSessionLimitReached)
        let last = try XCTUnwrap(harness.model.messages.last)
        XCTAssertEqual(last.kind, .notice)
        XCTAssertEqual(last.content, L10n.sessionLimit(2))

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
        XCTAssertEqual(harness.model.messages.last?.kind, .notice)
        XCTAssertEqual(harness.model.messages.last?.content, L10n.sessionLimit(5))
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
}
