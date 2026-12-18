import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Feedback and crisis card through `ChatViewModel` and the SwiftData store (BITB-429 P2).
@MainActor
final class FeedbackCrisisChatTests: XCTestCase {
    private static let crisisLine = #"data: {"type":"crisis_resources","resources":{"kind":"self_harm","country":"US","country_source":"locale","emergency":{"number":"911"},"lines":[{"name":"Line A","phone":"988","sms":"741741"}],"international_url":"https://example.test/help","available_countries":["US","GB"]}}"#

    private struct Harness {
        let model: ChatViewModel
        let api: FakeChatAPI
        let store: SwiftDataConversationStore
        let preferences: AppPreferences
    }

    private func makeHarness(
        scripts: [FakeChatAPI.Script] = [.lines(TestSupport.johnLines)],
        deviceRegion: String? = "US",
        feedbackSleeper: ((TimeInterval) async throws -> Void)? = nil
    ) throws -> Harness {
        let api = FakeChatAPI(scripts: scripts)
        let store = try TestSupport.makeStore()
        let preferences = TestSupport.makePreferences()
        let model = ChatViewModel(
            api: api,
            store: store,
            preferences: preferences,
            finalizeRetryDelay: 0,
            deviceRegion: { deviceRegion },
            feedbackSleeper: feedbackSleeper
        )
        return Harness(model: model, api: api, store: store, preferences: preferences)
    }

    private func rate(_ harness: Harness, _ message: ChatMessage, _ rating: FeedbackRating) async -> FeedbackViewModel {
        let feedback = harness.model.feedbackModel(for: message)
        feedback.tapThumb(rating)
        feedback.sendNow()
        await feedback.sendTask?.value
        return feedback
    }

    // MARK: Feedback

    func testTheReplyKeepsTheServerContextFeedbackNeeds() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Who loved the world?")
        let reply = harness.model.messages[1]
        XCTAssertEqual(reply.serverMessageId, "msg-1")
        XCTAssertEqual(reply.modelUsed, "test-model")
        XCTAssertEqual(reply.versesCited, ["John 3:16"])
        XCTAssertNotNil(reply.responseTimeMs)
        XCTAssertTrue(harness.model.canGiveFeedback(reply))
        XCTAssertFalse(harness.model.canGiveFeedback(harness.model.messages[0]), "no thumbs under the user's own message")
    }

    func testNoThumbsWithoutAServerMessageId() async throws {
        let harness = try makeHarness(scripts: [.lines([TestSupport.contentLine("Peace."), TestSupport.doneLine])])
        await harness.model.perform("Hello")
        let reply = harness.model.messages[1]
        XCTAssertNil(reply.serverMessageId)
        XCTAssertFalse(harness.model.canGiveFeedback(reply))
    }

    func testRatingSendsTheFullBitb398BodyAndLocksThePersistedMessage() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Who loved the world?")
        let reply = harness.model.messages[1]
        let feedback = harness.model.feedbackModel(for: reply)
        feedback.tapThumb(.negative)
        feedback.toggleReason(.wrongVerse)
        feedback.openComment()
        feedback.comment = "Not what I asked"
        feedback.sendNow()
        await feedback.sendTask?.value

        XCTAssertEqual(harness.api.feedbackRequests.count, 1)
        let request = try XCTUnwrap(harness.api.feedbackRequests.first)
        XCTAssertEqual(request.messageId, "msg-1")
        XCTAssertEqual(request.rating, .negative)
        XCTAssertEqual(request.userMessage, "Who loved the world?")
        XCTAssertEqual(request.assistantResponse, "God loved the world (John 3:16).")
        XCTAssertEqual(request.comment, "Not what I asked")
        XCTAssertEqual(request.reason, "wrong_verse")
        XCTAssertEqual(request.versesCited, ["John 3:16"])
        XCTAssertEqual(request.modelUsed, "test-model")
        XCTAssertNotNil(request.responseTimeMs)
        XCTAssertEqual(request.sessionId, harness.preferences.currentSessionId())

        XCTAssertEqual(feedback.phase, .recorded(.negative))
        XCTAssertEqual(harness.model.messages[1].feedbackRating, .negative)

        // Relaunch: a new view model over the same store restores the selected, locked state.
        let conversationId = try XCTUnwrap(harness.model.currentConversationId)
        let reopened = ChatViewModel(api: FakeChatAPI(), store: harness.store, preferences: TestSupport.makePreferences())
        reopened.loadConversation(id: conversationId)
        let restored = reopened.messages[1]
        XCTAssertEqual(restored.feedbackRating, .negative)
        XCTAssertEqual(restored.serverMessageId, "msg-1")
        XCTAssertEqual(restored.versesCited, ["John 3:16"])
        let restoredControls = reopened.feedbackModel(for: restored)
        XCTAssertEqual(restoredControls.phase, .recorded(.negative))
        XCTAssertTrue(restoredControls.isRecorded)
    }

    func testAFailedFeedbackRequestKeepsTheChoiceAndRetryRecordsIt() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Who loved the world?")
        harness.api.feedbackFailures = 1
        let feedback = await rate(harness, harness.model.messages[1], .positive)

        XCTAssertEqual(feedback.phase, .failed(.positive))
        XCTAssertNil(harness.model.messages[1].feedbackRating, "nothing is stored until the server accepted it")
        XCTAssertEqual(feedback.selectedRating, .positive)

        feedback.sendNow()
        await feedback.sendTask?.value
        XCTAssertEqual(feedback.phase, .recorded(.positive))
        XCTAssertEqual(harness.model.messages[1].feedbackRating, .positive)
        XCTAssertEqual(harness.api.feedbackRequests.count, 2)
    }

    func testTheSameMessageReusesItsControlsModel() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Hi")
        let reply = harness.model.messages[1]
        XCTAssertTrue(harness.model.feedbackModel(for: reply) === harness.model.feedbackModel(for: reply))
    }

    /// Lets the main-actor tasks run until the fake API has seen the feedback request.
    private func waitForFeedbackRequest(_ api: FakeChatAPI) async {
        var spins = 0
        while api.feedbackRequests.isEmpty && spins < 1000 {
            await Task.yield()
            spins += 1
        }
    }

    func testSwitchingConversationCancelsAPendingRatingSoNothingIsSent() async throws {
        // The injected sleeper returns at once, so the rating WOULD be sent when the task runs
        // unless switching conversation cancels the countdown.
        let harness = try makeHarness(feedbackSleeper: { _ in })
        await harness.model.perform("Hi")
        let first = harness.model.feedbackModel(for: harness.model.messages[1])
        first.tapThumb(.positive)
        let countdown = try XCTUnwrap(first.countdownTask)
        harness.model.startNewChat()
        await countdown.value
        await first.sendTask?.value
        XCTAssertTrue(harness.api.feedbackRequests.isEmpty, "a pending rating is cancelled, never sent")
    }

    func testSwitchingConversationLetsAnInFlightRatingFinishAndStoreIt() async throws {
        let harness = try makeHarness()
        await harness.model.perform("Who loved the world?")
        let conversationId = try XCTUnwrap(harness.model.currentConversationId)
        let gate = AsyncStream<Void>.makeStream()
        harness.api.feedbackWait = {
            for await _ in gate.stream { break }
        }
        let feedback = harness.model.feedbackModel(for: harness.model.messages[1])
        feedback.tapThumb(.positive)
        feedback.sendNow()
        await waitForFeedbackRequest(harness.api)
        XCTAssertEqual(feedback.phase, .sending(.positive))

        harness.model.startNewChat()
        gate.continuation.yield(())
        await feedback.sendTask?.value

        XCTAssertEqual(feedback.phase, .recorded(.positive), "the in-flight request was not cancelled")
        let stored = try harness.store.messages(conversationId: conversationId)
        XCTAssertEqual(stored[1].feedbackRating, .positive, "stored against the conversation it was sent from")
    }

    func testAFeedbackResultDoesNotOverwriteACrisisCardRefreshedDuringTheSend() async throws {
        let harness = try makeHarness(scripts: [.lines([Self.crisisLine] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let messageId = harness.model.messages[1].id
        let conversationId = try XCTUnwrap(harness.model.currentConversationId)
        let gate = AsyncStream<Void>.makeStream()
        harness.api.feedbackWait = {
            for await _ in gate.stream { break }
        }
        harness.api.crisisResult = .success(CrisisResources(
            kind: "self_harm", country: "GB", countrySource: "override",
            emergency: CrisisEmergency(number: "999"), internationalUrl: "https://example.test/help",
            availableCountries: ["US", "GB"]
        ))
        let feedback = harness.model.feedbackModel(for: harness.model.messages[1])
        feedback.tapThumb(.positive)
        feedback.sendNow()
        await waitForFeedbackRequest(harness.api)

        await harness.model.selectCrisisCountry(messageId: messageId, code: "GB")
        gate.continuation.yield(())
        await feedback.sendTask?.value

        let stored = try harness.store.messages(conversationId: conversationId)
        XCTAssertEqual(stored[1].feedbackRating, .positive)
        XCTAssertEqual(stored[1].crisis?.emergencyNumber, "999", "the refreshed card is kept")
        XCTAssertEqual(harness.model.messages[1].crisis?.emergencyNumber, "999")
    }

    func testStoredMessageRoundTripKeepsEveryNewField() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "c1", title: "T", at: Date(timeIntervalSince1970: 1))
        let card = CrisisResources(kind: "threat_to_others", country: "GB", emergency: CrisisEmergency(number: "999"),
                                   lines: [CrisisLine(name: "L", phone: "1")], internationalUrl: "https://example.test",
                                   availableCountries: ["GB"])
        try store.save(ChatMessage(
            id: "m1", role: .assistant, content: "Answer",
            serverMessageId: "srv-1", modelUsed: "mdl", versesCited: ["John 3:16"], responseTimeMs: 987,
            feedbackRating: .positive, crisis: card
        ), conversationId: "c1")
        let loaded = try XCTUnwrap(try store.messages(conversationId: "c1").first)
        XCTAssertEqual(loaded.serverMessageId, "srv-1")
        XCTAssertEqual(loaded.modelUsed, "mdl")
        XCTAssertEqual(loaded.versesCited, ["John 3:16"])
        XCTAssertEqual(loaded.responseTimeMs, 987)
        XCTAssertEqual(loaded.feedbackRating, .positive)
        XCTAssertEqual(loaded.crisis, card)

        // Saving the same message again with a changed rating updates it in place.
        var changed = loaded
        changed.feedbackRating = .negative
        try store.save(changed, conversationId: "c1")
        let again = try store.messages(conversationId: "c1")
        XCTAssertEqual(again.count, 1)
        XCTAssertEqual(again[0].feedbackRating, .negative)
    }

    func testAnOldRowWithoutTheNewFieldsStillLoads() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c", title: "T", at: Date(timeIntervalSince1970: 1))
        container.mainContext.insert(StoredMessage(
            id: "old", conversationId: "c", ordinal: 0, role: "assistant", content: "Old reply",
            citationsJSON: nil, followUpsJSON: nil, isInterrupted: false, createdAt: Date(timeIntervalSince1970: 1)
        ))
        try container.mainContext.save()
        let loaded = try XCTUnwrap(try store.messages(conversationId: "c").first)
        XCTAssertNil(loaded.feedbackRating)
        XCTAssertNil(loaded.serverMessageId)
        XCTAssertNil(loaded.crisis)
        XCTAssertTrue(loaded.versesCited.isEmpty)
        XCTAssertFalse(ChatViewModel(api: FakeChatAPI(), store: store, preferences: TestSupport.makePreferences()).canGiveFeedback(loaded))
    }

    // MARK: Crisis card

    func testRequestOptsInToTheCardAndSendsTheDeviceRegion() async throws {
        let harness = try makeHarness(deviceRegion: "IT")
        await harness.model.perform("Hello")
        let request = try XCTUnwrap(harness.api.requests.first)
        XCTAssertTrue(request.supportsCrisisCard)
        XCTAssertEqual(request.region, "IT")
        XCTAssertFalse(request.regionOverride)
    }

    func testNoRegionIsSentWhenTheDeviceHasNone() async throws {
        let harness = try makeHarness(deviceRegion: nil)
        await harness.model.perform("Hello")
        XCTAssertNil(harness.api.requests.first?.region)
        XCTAssertFalse(harness.api.requests.first?.regionOverride ?? true)
    }

    func testCrisisEventBecomesTheCardAboveTheAnswerAndIsPersisted() async throws {
        let harness = try makeHarness(scripts: [.lines([Self.crisisLine] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let reply = harness.model.messages[1]
        XCTAssertEqual(reply.crisis?.emergencyNumber, "911")
        XCTAssertEqual(reply.crisis?.lines.first?.phone, "988")
        XCTAssertEqual(reply.content, "God loved the world (John 3:16).", "the answer text still shows")

        let conversationId = try XCTUnwrap(harness.model.currentConversationId)
        let reloaded = try harness.store.messages(conversationId: conversationId)
        XCTAssertEqual(reloaded[1].crisis, reply.crisis)
    }

    func testACardWithNoAnswerTextIsKeptAndNeverBlank() async throws {
        let harness = try makeHarness(scripts: [.lines([Self.crisisLine])])
        await harness.model.perform("I feel hopeless")
        XCTAssertEqual(harness.model.messages.count, 2)
        XCTAssertNotNil(harness.model.messages[1].crisis)
        XCTAssertFalse(harness.model.messages[1].isStreaming)
    }

    func testAnEmptyCardPayloadStillLeavesTheAnswer() async throws {
        let empty = #"data: {"type":"crisis_resources","resources":{}}"#
        let harness = try makeHarness(scripts: [.lines([empty] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        XCTAssertEqual(harness.model.messages[1].content, "God loved the world (John 3:16).")
        let card = try XCTUnwrap(harness.model.messages[1].crisis)
        XCTAssertNil(CrisisCardModel(resources: card, languageCode: "en").emergency)
        XCTAssertNotNil(CrisisCardModel(resources: card, languageCode: "en").fallbackHint)
    }

    func testAMalformedCardEventStillShowsACardWithTheEmergencyFallback() async throws {
        let bad = #"data: {"type":"crisis_resources","resources":"nope"}"#
        let harness = try makeHarness(scripts: [.lines([bad] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let card = try XCTUnwrap(harness.model.messages[1].crisis, "never no helpline")
        XCTAssertEqual(harness.model.messages[1].content, "God loved the world (John 3:16).")
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let model = CrisisCardModel(resources: card, languageCode: code)
            XCTAssertNil(model.emergency, code)
            XCTAssertEqual(model.fallbackHint?.url.absoluteString, "tel:112", code)
            XCTAssertEqual(model.fallbackHint?.label, L10n.crisisLocalEmergencyHint("112"), code)
            XCTAssertTrue(model.fallbackHint?.label.contains("112") ?? false, code)
            XCTAssertFalse(model.fallbackHint?.label.contains("%") ?? true, code)
        }
        LocalizedBundle.shared.select("en")
    }

    func testADecodedCardWithNoLinesAndNoEmergencyShowsTheFallbackHint() async throws {
        let sparse = #"data: {"type":"crisis_resources","resources":{"kind":"self_harm","country":"US","lines":[],"available_countries":["US"]}}"#
        let harness = try makeHarness(scripts: [.lines([sparse] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let card = try XCTUnwrap(harness.model.messages[1].crisis)
        XCTAssertTrue(card.lines.isEmpty)
        XCTAssertNil(card.emergencyNumber)
        let model = CrisisCardModel(resources: card, languageCode: "en")
        XCTAssertEqual(model.fallbackHint?.url.absoluteString, "tel:112")
        XCTAssertNil(model.emergency)
    }

    func testPickingACountryStoresItAndSwapsTheCard() async throws {
        let harness = try makeHarness(scripts: [.lines([Self.crisisLine] + TestSupport.johnLines), .lines(TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let messageId = harness.model.messages[1].id
        harness.api.crisisResult = .success(CrisisResources(
            kind: "self_harm", country: "GB", countrySource: "override",
            emergency: CrisisEmergency(number: "999"), internationalUrl: "https://example.test/help",
            availableCountries: ["US", "GB"]
        ))

        await harness.model.selectCrisisCountry(messageId: messageId, code: "GB")

        let request = try XCTUnwrap(harness.api.crisisRequests.first)
        XCTAssertEqual(request.country, "GB")
        XCTAssertEqual(request.kind, "self_harm")
        XCTAssertEqual(request.language, "en")
        XCTAssertEqual(harness.model.messages[1].crisis?.emergencyNumber, "999")
        XCTAssertEqual(harness.preferences.crisisRegionOverride, "GB")

        // The pick applies to the next message: region + region_override.
        await harness.model.perform("Another")
        let next = try XCTUnwrap(harness.api.requests.last)
        XCTAssertEqual(next.region, "GB")
        XCTAssertTrue(next.regionOverride)

        // And the swapped card was saved with the message.
        let conversationId = try XCTUnwrap(harness.model.currentConversationId)
        let stored = try harness.store.messages(conversationId: conversationId)
        XCTAssertEqual(stored[1].crisis?.emergencyNumber, "999")
    }

    func testAFailedRefreshKeepsTheOldCardButStillStoresThePick() async throws {
        let harness = try makeHarness(scripts: [.lines([Self.crisisLine] + TestSupport.johnLines)])
        await harness.model.perform("I feel hopeless")
        let messageId = harness.model.messages[1].id
        harness.api.crisisResult = .failure(URLError(.notConnectedToInternet))

        await harness.model.selectCrisisCountry(messageId: messageId, code: "GB")

        XCTAssertEqual(harness.model.messages[1].crisis?.emergencyNumber, "911", "the old card stays")
        XCTAssertEqual(harness.preferences.crisisRegionOverride, "GB")
    }

    func testThePickedCountrySurvivesRelaunch() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults, languageCode: "en")
        XCTAssertNil(preferences.crisisRegionOverride)
        preferences.setCrisisRegionOverride("it")
        XCTAssertEqual(preferences.crisisRegionOverride, "IT")
        XCTAssertEqual(AppPreferences(defaults: defaults, languageCode: "en").crisisRegionOverride, "IT")
        preferences.setCrisisRegionOverride("  ")
        XCTAssertEqual(preferences.crisisRegionOverride, "IT", "a blank pick is ignored")
    }
}
