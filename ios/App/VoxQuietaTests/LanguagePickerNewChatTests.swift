import SwiftUI
import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// BITB-445: the header language sheet and the Settings picker start a new chat when the language changes.
@MainActor
final class LanguagePickerNewChatTests: XCTestCase {
    private enum PickerKind: CaseIterable {
        case headerSheet
        case settings
    }

    private struct Harness {
        let model: ChatViewModel
        let api: FakeChatAPI
        let store: SwiftDataConversationStore
        let preferences: AppPreferences
    }

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    private func makeHarness(
        scripts: [FakeChatAPI.Script] = [.lines(TestSupport.johnLines)],
        preferences: AppPreferences? = nil
    ) throws -> Harness {
        let api = FakeChatAPI(scripts: scripts)
        let store = try TestSupport.makeStore()
        let resolved = preferences ?? TestSupport.makePreferences()
        let model = ChatViewModel(api: api, store: store, preferences: resolved, finalizeRetryDelay: 0)
        return Harness(model: model, api: api, store: store, preferences: resolved)
    }

    /// Picks `value` through the real view, wired to the view model as `ChatScreen` wires it.
    private func pick(_ value: String, in kind: PickerKind, _ harness: Harness) {
        let model = harness.model
        let preferences = harness.preferences
        let onSelect: (String) -> Void = { _ = model.selectLanguage($0, in: preferences) }
        switch kind {
        case .headerSheet:
            LanguagePickerSheet(preferences: preferences, onSelect: onSelect).choose(value)
        case .settings:
            let view = SettingsView(
                model: SettingsViewModel(api: FakeScriptureAPI(), languageCode: preferences.languageCode),
                preferences: preferences,
                frontendURL: nil,
                onSelectLanguage: onSelect
            )
            view.languageBinding.wrappedValue = value
        }
    }

    /// One finished turn, so there is a thread, a session and a count to reset.
    private func finishOneTurn(_ harness: Harness) async {
        await harness.model.perform("Who loved the world?")
        XCTAssertEqual(harness.model.messages.count, 2)
        XCTAssertEqual(harness.preferences.interactionCount, 1)
    }

    private func assertNewChat(
        _ harness: Harness,
        oldConversation: String,
        oldSession: String,
        file: StaticString = #filePath,
        line: UInt = #line
    ) throws {
        XCTAssertTrue(harness.model.messages.isEmpty, file: file, line: line)
        XCTAssertNil(harness.model.currentConversationId, file: file, line: line)
        XCTAssertNotEqual(harness.preferences.currentSessionId(), oldSession, file: file, line: line)
        XCTAssertEqual(harness.preferences.interactionCount, 0, file: file, line: line)
        let saved = try harness.store.messages(conversationId: oldConversation)
        XCTAssertEqual(saved.count, 2, "the old conversation is kept", file: file, line: line)
    }

    private func assertSameChat(
        _ harness: Harness,
        conversation: String,
        session: String,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        XCTAssertEqual(harness.model.messages.count, 2, file: file, line: line)
        XCTAssertEqual(harness.model.currentConversationId, conversation, file: file, line: line)
        XCTAssertEqual(harness.preferences.currentSessionId(), session, file: file, line: line)
        XCTAssertEqual(harness.preferences.interactionCount, 1, file: file, line: line)
    }

    func testPickingADifferentLanguageStartsANewChat() async throws {
        for kind in PickerKind.allCases {
            let harness = try makeHarness()
            await finishOneTurn(harness)
            let conversation = try XCTUnwrap(harness.model.currentConversationId)
            let session = harness.preferences.currentSessionId()

            pick("de", in: kind, harness)

            XCTAssertEqual(harness.preferences.languageCode, "de")
            try assertNewChat(harness, oldConversation: conversation, oldSession: session)
        }
    }

    func testPickingTheLanguageInUseChangesNothing() async throws {
        for kind in PickerKind.allCases {
            let harness = try makeHarness()
            await finishOneTurn(harness)
            let conversation = try XCTUnwrap(harness.model.currentConversationId)
            let session = harness.preferences.currentSessionId()

            pick("en", in: kind, harness)

            XCTAssertEqual(harness.preferences.languageCode, "en")
            assertSameChat(harness, conversation: conversation, session: session)
        }
    }

    func testDeviceDefaultResolvingToTheSameLanguageKeepsTheChat() async throws {
        let device = LanguageSupport.deviceLanguageCode()
        for kind in PickerKind.allCases {
            let preferences = AppPreferences(defaults: TestSupport.makeDefaults(), languageCode: device)
            preferences.setAIProcessingAllowed(true)
            let harness = try makeHarness(preferences: preferences)
            await finishOneTurn(harness)
            let conversation = try XCTUnwrap(harness.model.currentConversationId)
            let session = preferences.currentSessionId()

            pick("", in: kind, harness)

            XCTAssertEqual(preferences.languageSelection, "")
            XCTAssertEqual(preferences.languageCode, device)
            assertSameChat(harness, conversation: conversation, session: session)
        }
    }

    func testDeviceDefaultResolvingToAnotherLanguageStartsANewChat() async throws {
        let device = LanguageSupport.deviceLanguageCode()
        let other = device == "de" ? "fr" : "de"
        for kind in PickerKind.allCases {
            let preferences = AppPreferences(defaults: TestSupport.makeDefaults(), languageCode: other)
            preferences.setAIProcessingAllowed(true)
            let harness = try makeHarness(preferences: preferences)
            await finishOneTurn(harness)
            let conversation = try XCTUnwrap(harness.model.currentConversationId)
            let session = preferences.currentSessionId()

            pick("", in: kind, harness)

            XCTAssertEqual(preferences.languageCode, device)
            try assertNewChat(harness, oldConversation: conversation, oldSession: session)
        }
    }

    func testLanguageChangeMidStreamKeepsThePartialReplyInTheOldConversation() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let harness = try makeHarness(scripts: [.stream(stream)])
        harness.model.inputText = "First"
        harness.model.send()
        await waitUntil { harness.api.requests.count == 1 }
        for event in SSEParser.parse(lines: [TestSupport.contentLine("Partial")]) {
            continuation.yield(event)
        }
        await waitUntil { harness.model.messages.last?.content == "Partial" }
        let oldConversation = try XCTUnwrap(harness.model.currentConversationId)

        pick("de", in: .headerSheet, harness)
        let newSession = harness.preferences.currentSessionId()
        continuation.finish()
        await harness.model.currentTask?.value

        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertNil(harness.model.currentConversationId)
        XCTAssertFalse(harness.model.isStreaming)
        XCTAssertNil(harness.model.errorMessage)
        XCTAssertEqual(harness.preferences.interactionCount, 0)
        XCTAssertEqual(harness.preferences.currentSessionId(), newSession)
        let saved = try harness.store.messages(conversationId: oldConversation)
        XCTAssertEqual(saved.last?.content, "Partial")
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
    }

    func testChangingLanguageInAnEmptyChatCreatesNoHistoryRow() throws {
        let harness = try makeHarness()
        XCTAssertTrue(harness.model.selectLanguage("de", in: harness.preferences))
        XCTAssertTrue(try harness.store.conversations().isEmpty)
    }

    func testUnsupportedCodeChangesNothing() async throws {
        let harness = try makeHarness()
        await finishOneTurn(harness)
        let conversation = try XCTUnwrap(harness.model.currentConversationId)
        let session = harness.preferences.currentSessionId()

        XCTAssertFalse(harness.model.selectLanguage("xx", in: harness.preferences))

        XCTAssertEqual(harness.preferences.languageCode, "en")
        assertSameChat(harness, conversation: conversation, session: session)
    }

    func testLaunchPreservesTheSession() {
        let defaults = TestSupport.makeDefaults()
        let previous = AppPreferences(defaults: defaults)
        let session = previous.currentSessionId()
        previous.setInteractionCount(3)

        let preferences = AppPreferences(defaults: defaults)
        _ = ChatViewModel(api: FakeChatAPI(), store: NoopConversationStore(), preferences: preferences)

        XCTAssertEqual(preferences.currentSessionId(), session)
        XCTAssertEqual(preferences.interactionCount, 3)
    }

    private func waitUntil(_ condition: () -> Bool, file: StaticString = #filePath, line: UInt = #line) async {
        for _ in 0..<300 {
            if condition() { return }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTFail("timed out waiting for the condition", file: file, line: line)
    }
}
