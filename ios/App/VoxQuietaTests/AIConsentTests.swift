import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Permission before chat text goes to third-party AI services (BITB-531).
@MainActor
final class AIConsentTests: XCTestCase {
    private struct Harness {
        let model: ChatViewModel
        let api: FakeChatAPI
        let store: SwiftDataConversationStore
        let preferences: AppPreferences
        let defaults: UserDefaults
    }

    override func setUp() {
        super.setUp()
        LocalizedBundle.shared.select("en")
    }

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    private func makeHarness(
        scripts: [FakeChatAPI.Script] = [.lines(TestSupport.johnLines)],
        aiAllowed: Bool = false
    ) throws -> Harness {
        let defaults = TestSupport.makeDefaults()
        let preferences = TestSupport.makePreferences(defaults: defaults, aiAllowed: aiAllowed)
        let api = FakeChatAPI(scripts: scripts)
        let store = try TestSupport.makeStore()
        let model = ChatViewModel(api: api, store: store, preferences: preferences, finalizeRetryDelay: 0)
        return Harness(model: model, api: api, store: store, preferences: preferences, defaults: defaults)
    }

    private func assertAskedAndNothingSent(
        _ harness: Harness,
        text: String,
        file: StaticString = #filePath,
        line: UInt = #line
    ) async throws {
        await harness.model.currentTask?.value
        XCTAssertTrue(harness.model.showsAIConsent, file: file, line: line)
        XCTAssertEqual(harness.model.inputText, text, file: file, line: line)
        XCTAssertTrue(harness.api.requests.isEmpty, file: file, line: line)
        XCTAssertTrue(harness.api.finalizeRequests.isEmpty, file: file, line: line)
        XCTAssertTrue(harness.model.messages.isEmpty, file: file, line: line)
        XCTAssertTrue(try harness.store.conversations().isEmpty, file: file, line: line)
    }

    // MARK: Without permission

    func testATypedSendWithoutPermissionSendsNothingAndAsks() async throws {
        let harness = try makeHarness()
        harness.model.inputText = "Something personal"
        harness.model.send()
        try await assertAskedAndNothingSent(harness, text: "Something personal")
    }

    func testAStarterQuestionWithoutPermissionSendsNothingAndAsks() async throws {
        let harness = try makeHarness()
        harness.model.sendPrompt("Help me forgive")
        try await assertAskedAndNothingSent(harness, text: "Help me forgive")
    }

    func testAFollowUpChipWithoutPermissionSendsNothingAndAsks() async throws {
        let harness = try makeHarness()
        harness.model.sendFollowUp("What is love?")
        try await assertAskedAndNothingSent(harness, text: "What is love?")
    }

    func testPerformWithoutPermissionMakesNoRequest() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Hello")
        XCTAssertTrue(harness.api.requests.isEmpty)
        XCTAssertTrue(harness.model.messages.isEmpty)
        XCTAssertTrue(try harness.store.conversations().isEmpty)
    }

    // MARK: The sheet's buttons

    func testAllowSendsTheWaitingMessageOnceAndIsRemembered() async throws {
        let harness = try makeHarness()
        harness.model.inputText = "Hello"
        harness.model.send()
        harness.model.allowAIProcessing()
        harness.model.allowAIProcessing()
        await harness.model.currentTask?.value

        XCTAssertFalse(harness.model.showsAIConsent)
        XCTAssertEqual(harness.api.requests.map { $0.message }, ["Hello"])
        XCTAssertEqual(harness.model.inputText, "")
        XCTAssertTrue(AppPreferences(defaults: harness.defaults, languageCode: "en").aiProcessingAllowed)
    }

    func testNotNowSendsNothingKeepsTheTextAndAsksAgain() async throws {
        let harness = try makeHarness()
        harness.model.inputText = "Hello"
        harness.model.send()
        harness.model.declineAIConsent()
        await harness.model.currentTask?.value

        XCTAssertFalse(harness.model.showsAIConsent)
        XCTAssertEqual(harness.model.inputText, "Hello")
        XCTAssertTrue(harness.api.requests.isEmpty)
        XCTAssertFalse(harness.preferences.aiProcessingAllowed)

        harness.model.send()
        try await assertAskedAndNothingSent(harness, text: "Hello")
    }

    func testANewChatClosesTheSheetAndSendsNothing() async throws {
        let harness = try makeHarness()
        harness.model.inputText = "Hello"
        harness.model.send()

        harness.model.startNewChat()
        harness.model.allowAIProcessing()
        await harness.model.currentTask?.value

        XCTAssertFalse(harness.model.showsAIConsent)
        XCTAssertFalse(harness.preferences.aiProcessingAllowed)
        XCTAssertTrue(harness.api.requests.isEmpty)
    }

    func testAllowAtTheSessionLimitKeepsTheTextAndSendsNothing() async throws {
        let harness = try makeHarness()
        harness.model.inputText = "Hello"
        harness.model.send()
        harness.preferences.setInteractionCount(harness.preferences.sessionMaxRequests)

        harness.model.allowAIProcessing()
        await harness.model.currentTask?.value

        XCTAssertFalse(harness.model.showsAIConsent)
        XCTAssertTrue(harness.preferences.aiProcessingAllowed)
        XCTAssertTrue(harness.model.isSessionLimitReached)
        XCTAssertEqual(harness.model.inputText, "Hello")
        XCTAssertTrue(harness.api.requests.isEmpty)
    }

    // MARK: Withdrawal and versions

    func testWithdrawingMakesTheNextSendAskAgain() async throws {
        let harness = try makeHarness(aiAllowed: true)
        await harness.model.perform("First")

        harness.preferences.setAIProcessingAllowed(false)
        harness.model.inputText = "Second"
        harness.model.send()
        await harness.model.currentTask?.value

        XCTAssertTrue(harness.model.showsAIConsent)
        XCTAssertEqual(harness.model.inputText, "Second")
        XCTAssertEqual(harness.api.requests.count, 1)
        XCTAssertFalse(AppPreferences(defaults: harness.defaults, languageCode: "en").aiProcessingAllowed)
    }

    func testWithdrawingMidStreamSkipsFinalize() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let harness = try makeHarness(scripts: [.stream(stream)], aiAllowed: true)
        harness.model.inputText = "First"
        harness.model.send()
        await waitUntil { harness.api.requests.count == 1 }
        for event in SSEParser.parse(lines: [TestSupport.contentLine("Partial")]) {
            continuation.yield(event)
        }
        await waitUntil { harness.model.messages.last?.content == "Partial" }

        harness.preferences.setAIProcessingAllowed(false)
        continuation.finish()
        await harness.model.currentTask?.value

        XCTAssertTrue(harness.api.finalizeRequests.isEmpty)
        XCTAssertEqual(harness.model.messages.last?.content, "Partial")
        XCTAssertEqual(harness.model.messages.last?.isInterrupted, true)
        XCTAssertNil(harness.model.errorMessage)
    }

    func testWithdrawingStopsTheFinalizeRetry() async throws {
        let harness = try makeHarness(
            scripts: [.lines([TestSupport.metadataLine, TestSupport.contentLine("Partial")])],
            aiAllowed: true
        )
        harness.api.finalizeFailures = 1
        let preferences = harness.preferences
        harness.api.onFinalize = { preferences.setAIProcessingAllowed(false) }

        await harness.model.perform("First")

        XCTAssertEqual(harness.api.finalizeRequests.count, 1)
        XCTAssertEqual(harness.model.messages.last?.isInterrupted, true)
    }

    func testAPermissionForAnOlderDisclosureDoesNotCount() {
        XCTAssertFalse(AppPreferences.isDisclosureCurrent(accepted: 0, current: 1))
        XCTAssertFalse(AppPreferences.isDisclosureCurrent(accepted: 1, current: 2))
        XCTAssertTrue(AppPreferences.isDisclosureCurrent(accepted: 2, current: 2))

        let defaults = TestSupport.makeDefaults()
        defaults.set(AppPreferences.aiDisclosureVersion - 1, forKey: AppPreferences.Keys.aiDisclosureAccepted)
        XCTAssertFalse(AppPreferences(defaults: defaults, languageCode: "en").aiProcessingAllowed)
        defaults.set(AppPreferences.aiDisclosureVersion, forKey: AppPreferences.Keys.aiDisclosureAccepted)
        XCTAssertTrue(AppPreferences(defaults: defaults, languageCode: "en").aiProcessingAllowed)
    }

    func testPermissionSurvivesANewChat() throws {
        let harness = try makeHarness(aiAllowed: true)
        harness.model.startNewChat()
        XCTAssertTrue(harness.preferences.aiProcessingAllowed)
    }

    // MARK: Wording

    func testEveryLanguageNamesTheThreeProvidersOnTheSheetAndInSettings() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let texts = [
                L10n.aiConsentTitle, L10n.aiConsentBody, L10n.aiConsentOpenRouter, L10n.aiConsentAzure,
                L10n.aiConsentOpenAI, L10n.aiConsentChoice, L10n.aiConsentAllow, L10n.aiConsentNotNow,
                L10n.aiSettingsSection, L10n.aiSettingsToggle, L10n.aiSettingsFooter,
            ]
            XCTAssertFalse(texts.contains { $0.isEmpty }, code)
            XCTAssertTrue(L10n.aiConsentOpenRouter.contains("OpenRouter"), code)
            XCTAssertTrue(L10n.aiConsentAzure.contains("Microsoft Azure"), code)
            XCTAssertTrue(L10n.aiConsentOpenAI.contains("OpenAI"), code)
            for provider in ["OpenRouter", "Microsoft Azure", "OpenAI"] {
                XCTAssertTrue(L10n.aiSettingsFooter.contains(provider), "\(code) \(provider)")
            }
        }
    }

    private func waitUntil(_ condition: () -> Bool, file: StaticString = #filePath, line: UInt = #line) async {
        for _ in 0..<300 {
            if condition() { return }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTFail("timed out waiting for the condition", file: file, line: line)
    }
}
