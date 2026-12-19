import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Follow-up chips and the language-switch banner (BITB-438).
@MainActor
final class ChatExtrasTests: XCTestCase {
    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    private func makeModel(
        scripts: [FakeChatAPI.Script],
        max: Int = 10,
        preferences: AppPreferences? = nil
    ) throws -> (ChatViewModel, FakeChatAPI, AppPreferences) {
        let api = FakeChatAPI(scripts: scripts)
        let prefs = preferences ?? TestSupport.makePreferences(max: max)
        let model = ChatViewModel(
            api: api,
            store: try TestSupport.makeStore(),
            preferences: prefs,
            finalizeRetryDelay: 0
        )
        return (model, api, prefs)
    }

    private func metadataLine(suggestion: String) -> String {
        return #"data: {"type":"metadata","message_id":"msg-1","model":"test-model","language_suggestion":""# + suggestion + #""}"#
    }

    // MARK: Visibility rule

    func testFollowUpsShowOnlyUnderTheLatestFinishedAssistantMessageWithSuggestions() {
        let chips = ["What is love?"]
        func show(
            index: Int = 3,
            lastIndex: Int = 3,
            role: ChatMessage.Role = .assistant,
            isLoading: Bool = false,
            limit: Bool = false,
            followUps: [String] = chips,
            enabled: Bool = true
        ) -> Bool {
            return FollowUpChips.shouldShow(
                index: index,
                lastIndex: lastIndex,
                role: role,
                isLoading: isLoading,
                isSessionLimitReached: limit,
                followUps: followUps,
                enabled: enabled
            )
        }
        XCTAssertTrue(show())
        XCTAssertFalse(show(index: 2), "not the latest message")
        XCTAssertFalse(show(role: .user))
        XCTAssertFalse(show(isLoading: true))
        XCTAssertFalse(show(limit: true))
        XCTAssertFalse(show(followUps: []))
        XCTAssertFalse(show(enabled: false))
        XCTAssertTrue(FollowUpChips.followUpsEnabled)
    }

    // MARK: Chips in the view model

    func testFollowUpsOfTheLatestAnswerAreExposedAndTapSendsTheText() async throws {
        let (model, api, _) = try makeModel(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        model.sendPrompt("Tell me about love")
        await model.currentTask?.value
        XCTAssertEqual(model.followUps, ["What is love?"])
        XCTAssertTrue(model.showsFollowUps(at: model.messages.count - 1))
        XCTAssertFalse(model.showsFollowUps(at: 0))

        model.sendFollowUp("What is love?")
        await model.currentTask?.value

        XCTAssertEqual(api.requests.count, 2)
        XCTAssertEqual(api.requests.last?.message, "What is love?")
        XCTAssertEqual(model.messages.filter { $0.role == .user }.count, 2)
        // Both answers carry follow-ups, but only the last one shows chips (checked below).
        XCTAssertEqual(model.messages.filter { $0.role == .assistant && !$0.followUps.isEmpty }.count, 2)
        XCTAssertFalse(model.showsFollowUps(at: 1))
    }

    func testChipTapIsIgnoredWhileStreamingAtTheLimitOrWithASendPending() throws {
        let (pending, pendingAPI, _) = try makeModel(scripts: [.lines(TestSupport.johnLines)])
        pending.inputText = "my draft"
        pending.send()
        pending.sendFollowUp("a chip")
        XCTAssertEqual(pending.inputText, "my draft")
        XCTAssertEqual(pendingAPI.requests.count, 0)

        let limitPrefs = TestSupport.makePreferences(max: 1)
        limitPrefs.setInteractionCount(1)
        let (limited, limitedAPI, _) = try makeModel(scripts: [], preferences: limitPrefs)
        XCTAssertTrue(limited.isSessionLimitReached)
        limited.sendFollowUp("a chip")
        XCTAssertTrue(limited.messages.isEmpty)
        XCTAssertTrue(limitedAPI.requests.isEmpty)
    }

    func testFollowUpsAreHiddenWhileStreamingAndClearedByANewChat() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let (model, _, _) = try makeModel(scripts: [.lines(TestSupport.johnLines), .stream(stream)])
        model.sendPrompt("Tell me about love")
        await model.currentTask?.value
        XCTAssertFalse(model.followUps.isEmpty)

        model.sendFollowUp("What is love?")
        var spins = 0
        while model.messages.count < 4 && spins < 1000 {
            await Task.yield()
            spins += 1
        }
        XCTAssertEqual(model.messages.count, 4)
        XCTAssertTrue(model.messages.last?.isStreaming ?? false)
        XCTAssertTrue(model.followUps.isEmpty, "a streaming placeholder has no visible follow-ups")
        for index in model.messages.indices {
            XCTAssertFalse(model.showsFollowUps(at: index))
        }
        continuation.finish()
        await model.currentTask?.value

        model.startNewChat()
        XCTAssertTrue(model.followUps.isEmpty)
        XCTAssertFalse(model.showsFollowUps(at: 0))
    }

    func testFollowUpsAreHiddenWhenTheSessionLimitNoticeIsLast() async throws {
        let (model, _, _) = try makeModel(scripts: [.lines(TestSupport.johnLines)], max: 1)
        model.sendPrompt("Tell me about love")
        await model.currentTask?.value
        XCTAssertTrue(model.isSessionLimitReached)
        XCTAssertTrue(model.followUps.isEmpty)
        XCTAssertFalse(model.showsFollowUps(at: model.messages.count - 1))
    }

    func testALoadedConversationShowsTheFollowUpsStoredWithItsLatestAnswer() async throws {
        let (model, _, _) = try makeModel(scripts: [.lines(TestSupport.johnLines)])
        model.sendPrompt("Tell me about love")
        await model.currentTask?.value
        let id = try XCTUnwrap(model.currentConversationId)
        model.startNewChat()
        XCTAssertTrue(model.followUps.isEmpty)

        model.loadConversation(id: id)
        XCTAssertEqual(model.followUps, ["What is love?"])
    }

    // MARK: Banner rule

    func testBannerRuleBlankEqualDifferentAndUnknown() {
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: nil, currentLanguage: "en"))
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: "", currentLanguage: "en"))
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: "   ", currentLanguage: "en"))
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: "en", currentLanguage: "en"))
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: "xx", currentLanguage: "en"))
        XCTAssertEqual(LanguageSuggestion.visibleCode(suggestion: "it", currentLanguage: "en"), "it")
        XCTAssertEqual(LanguageSuggestion.visibleCode(suggestion: "zh-CN", currentLanguage: "en"), "zh")
        XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: "pt-BR", currentLanguage: "pt"))
    }

    func testBannerNameIsTheNativeNameInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            let other = code == "en" ? "de" : "en"
            XCTAssertEqual(LanguageSuggestion.visibleCode(suggestion: code, currentLanguage: other), code)
            XCTAssertNil(LanguageSuggestion.visibleCode(suggestion: code, currentLanguage: code))
            let name = LanguageSuggestion.displayName(forCode: code)
            XCTAssertFalse(name.isEmpty, code)
            XCTAssertNotEqual(name, code, code)
            XCTAssertEqual(name, LanguageSupport.nativeName(for: code))
        }
        XCTAssertEqual(LanguageSuggestion.displayName(forCode: "ar"), "العربية")
    }

    func testBannerAndChipStringsExistInEveryLanguage() {
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            XCTAssertFalse(L10n.followUpsLabel.isEmpty, code)
            XCTAssertFalse(L10n.languageSwitchSwitch.isEmpty, code)
            XCTAssertFalse(L10n.languageSwitchDismiss.isEmpty, code)
            let text = L10n.languageSwitchText("NAME")
            XCTAssertTrue(text.contains("NAME"), code)
        }
    }

    // MARK: Banner in the view model

    func testServerSuggestionShowsTheBannerOnlyForADifferentLanguage() async throws {
        let (model, _, _) = try makeModel(scripts: [.lines([metadataLine(suggestion: "it"), TestSupport.doneLine])])
        model.sendPrompt("Ciao")
        await model.currentTask?.value
        XCTAssertEqual(model.languageSuggestion, "it")

        let (same, _, _) = try makeModel(scripts: [.lines([metadataLine(suggestion: "en"), TestSupport.doneLine])])
        same.sendPrompt("Hello")
        await same.currentTask?.value
        XCTAssertNil(same.languageSuggestion)
    }

    func testDismissHidesTheBannerAndANewSendClearsIt() async throws {
        let (model, _, _) = try makeModel(scripts: [
            .lines([metadataLine(suggestion: "de"), TestSupport.doneLine]),
            .lines(TestSupport.johnLines),
        ])
        model.sendPrompt("Hallo")
        await model.currentTask?.value
        XCTAssertEqual(model.languageSuggestion, "de")
        model.dismissLanguageSuggestion()
        XCTAssertNil(model.languageSuggestion)

        model.sendPrompt("Hallo again")
        await model.currentTask?.value
        XCTAssertNil(model.languageSuggestion)
    }

    func testSwitchAppliesTheLanguageAndStartsANewChat() async throws {
        let (model, _, preferences) = try makeModel(scripts: [.lines([metadataLine(suggestion: "es"), TestSupport.doneLine])])
        model.sendPrompt("Hola")
        await model.currentTask?.value
        XCTAssertEqual(model.languageSuggestion, "es")
        XCTAssertFalse(model.messages.isEmpty)

        let switched = model.acceptLanguageSuggestion { preferences.applyLanguageSelection($0) }

        XCTAssertTrue(switched)
        XCTAssertEqual(preferences.languageCode, "es")
        XCTAssertTrue(model.messages.isEmpty)
        XCTAssertNil(model.currentConversationId)
        XCTAssertNil(model.languageSuggestion)
    }

    func testSwitchWithoutASuggestionDoesNothing() throws {
        let (model, _, preferences) = try makeModel(scripts: [])
        var called = false
        let switched = model.acceptLanguageSuggestion { _ in called = true }
        XCTAssertFalse(switched)
        XCTAssertFalse(called)
        XCTAssertEqual(preferences.languageCode, "en")
    }

    // MARK: Flow layout packing

    func testChipsWrapToANewRowWhenTheNextOneDoesNotFit() {
        let sizes = [CGSize(width: 100, height: 44), CGSize(width: 100, height: 44), CGSize(width: 100, height: 44)]
        let packed = FlowPacking.place(sizes: sizes, maxWidth: 250, spacing: 8)
        XCTAssertEqual(packed.frames[0].origin, CGPoint(x: 0, y: 0))
        XCTAssertEqual(packed.frames[1].origin, CGPoint(x: 108, y: 0))
        XCTAssertEqual(packed.frames[2].origin, CGPoint(x: 0, y: 52))
        XCTAssertEqual(packed.size, CGSize(width: 208, height: 96))
    }

    func testEmptyAndOversizedChips() {
        XCTAssertEqual(FlowPacking.place(sizes: [], maxWidth: 100, spacing: 8).size, .zero)
        let packed = FlowPacking.place(
            sizes: [CGSize(width: 300, height: 44), CGSize(width: 50, height: 44)],
            maxWidth: 200,
            spacing: 8
        )
        XCTAssertEqual(packed.frames[0].origin, CGPoint(x: 0, y: 0))
        XCTAssertEqual(packed.frames[1].origin, CGPoint(x: 0, y: 52))
    }
}
