import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// The chat shell (BITB-428): state that must survive a change of layout, where a verse opens, and
/// the church-finder hand-over now that Settings can be a sheet of its own.
@MainActor
final class ChatShellModelTests: XCTestCase {
    private struct Harness {
        let shell: ChatShellModel
        let chat: ChatViewModel
        let chatAPI: FakeChatAPI
        let scriptureAPI: FakeScriptureAPI
        let preferences: AppPreferences
    }

    private func makeHarness(scripts: [FakeChatAPI.Script] = []) throws -> Harness {
        let chatAPI = FakeChatAPI(scripts: scripts)
        let scriptureAPI = FakeScriptureAPI()
        let store = try TestSupport.makeStore()
        let preferences = TestSupport.makePreferences()
        let chat = ChatViewModel(api: chatAPI, store: store, preferences: preferences, finalizeRetryDelay: 0)
        let shell = ChatShellModel(
            chat: chat,
            speech: SpeechController(engine: FakeSpeechEngine()),
            conversations: ConversationsViewModel(store: store),
            makeReaderModel: { target in
                return VerseSheetViewModel(target: target, api: scriptureAPI, preferences: preferences)
            }
        )
        return Harness(shell: shell, chat: chat, chatAPI: chatAPI, scriptureAPI: scriptureAPI, preferences: preferences)
    }

    private let john = VerseTarget(book: "John", chapter: 3, verse: 16, verseEnd: nil, title: "John 3:16")
    private let psalm = VerseTarget(book: "Psalms", chapter: 23, verse: 1, verseEnd: nil, title: "Psalm 23:1")

    // MARK: State across layouts

    func testTheOpenChatSurvivesEveryLayoutChange() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)])
        await harness.chat.perform("Who loved the world?")
        harness.chat.inputText = "A half-typed question"
        harness.shell.scrollAnchorId = harness.chat.messages[0].id
        let chatBefore = harness.shell.chat
        let countBefore = harness.chat.messages.count
        let conversationBefore = harness.chat.currentConversationId
        XCTAssertNotNil(conversationBefore)

        for mode in [LayoutMode.wide, .medium, .compact, .wide, .compact] {
            harness.shell.apply(mode: mode)
            XCTAssertEqual(harness.shell.mode, mode)
            XCTAssertTrue(harness.shell.chat === chatBefore)
            XCTAssertEqual(harness.shell.chat.inputText, "A half-typed question")
            XCTAssertEqual(harness.shell.chat.messages.count, countBefore)
            XCTAssertEqual(harness.shell.chat.currentConversationId, conversationBefore)
            XCTAssertEqual(harness.shell.scrollAnchorId, harness.chat.messages[0].id)
        }
    }

    func testLeavingTheCompactLayoutClosesTheHistorySheet() throws {
        let harness = try makeHarness()
        harness.shell.showHistory = true
        harness.shell.apply(mode: .medium)
        XCTAssertFalse(harness.shell.showHistory)
        harness.shell.apply(mode: .compact)
        harness.shell.showHistory = true
        harness.shell.apply(mode: .compact)
        XCTAssertTrue(harness.shell.showHistory, "staying compact leaves the sheet alone")
    }

    func testToggleSidebarFlipsVisibility() throws {
        let harness = try makeHarness()
        XCTAssertTrue(harness.shell.sidebarVisible)
        harness.shell.toggleSidebar()
        XCTAssertFalse(harness.shell.sidebarVisible)
        harness.shell.toggleSidebar()
        XCTAssertTrue(harness.shell.sidebarVisible)
    }

    // MARK: Verses

    func testInTheWideLayoutAVerseFillsTheReaderPane() throws {
        let harness = try makeHarness()
        harness.shell.apply(mode: .wide)
        harness.shell.openVerse(john)
        XCTAssertEqual(harness.shell.readerModel?.target, john)
        XCTAssertNil(harness.shell.verseSheetTarget)
        harness.shell.openVerse(psalm)
        XCTAssertEqual(harness.shell.readerModel?.target, psalm)
    }

    func testInTheMediumAndCompactLayoutsAVerseOpensASheet() throws {
        for mode in [LayoutMode.medium, .compact] {
            let harness = try makeHarness()
            harness.shell.apply(mode: mode)
            harness.shell.openVerse(john)
            XCTAssertEqual(harness.shell.verseSheetTarget, john, "\(mode)")
            XCTAssertNil(harness.shell.readerModel, "\(mode)")
        }
    }

    func testAnOpenSheetMovesIntoThePaneWhenTheWindowWidens() throws {
        let harness = try makeHarness()
        harness.shell.apply(mode: .medium)
        harness.shell.openVerse(john)
        XCTAssertEqual(harness.shell.verseSheetTarget, john)
        harness.shell.apply(mode: .wide)
        XCTAssertNil(harness.shell.verseSheetTarget)
        XCTAssertEqual(harness.shell.readerModel?.target, john)
    }

    func testTheReaderModelIsKeptWhenTheWindowNarrowsAndWidensAgain() throws {
        let harness = try makeHarness()
        harness.shell.apply(mode: .wide)
        harness.shell.openVerse(john)
        let model = try XCTUnwrap(harness.shell.readerModel)
        harness.shell.apply(mode: .medium)
        XCTAssertTrue(harness.shell.readerModel === model)
        harness.shell.apply(mode: .wide)
        XCTAssertTrue(harness.shell.readerModel === model)
        XCTAssertNil(harness.shell.verseSheetTarget)
    }

    func testANewChatKeepsTheReadersChapter() throws {
        let harness = try makeHarness()
        harness.shell.apply(mode: .wide)
        harness.shell.openVerse(john)
        harness.shell.startNewChat()
        XCTAssertEqual(harness.shell.readerModel?.target, john)
        XCTAssertNil(harness.shell.scrollAnchorId)
    }

    // MARK: Conversations

    func testOpeningAConversationLoadsItAndClosesTheHistorySheet() async throws {
        let harness = try makeHarness(scripts: [.lines(TestSupport.johnLines)])
        await harness.chat.perform("Who loved the world?")
        let id = try XCTUnwrap(harness.chat.currentConversationId)
        harness.shell.startNewChat()
        XCTAssertTrue(harness.chat.messages.isEmpty)
        harness.shell.showHistory = true
        harness.shell.scrollAnchorId = "stale"
        harness.shell.openConversation(id: id)
        XCTAssertEqual(harness.chat.currentConversationId, id)
        XCTAssertEqual(harness.chat.messages.count, 2)
        XCTAssertFalse(harness.shell.showHistory)
        XCTAssertNil(harness.shell.scrollAnchorId)
    }

    // MARK: Church finder hand-over

    func testTheFinderOpensAtOnceWhenNoMenuIsUp() throws {
        let harness = try makeHarness()
        harness.shell.requestChurchFinder()
        XCTAssertTrue(harness.shell.showChurchFinder)
        XCTAssertFalse(harness.shell.churchHandoff.isPending)
    }

    func testTheFinderWaitsForTheSettingsSheetToDismissAndOpensOnce() throws {
        let harness = try makeHarness()
        harness.shell.apply(mode: .medium)
        harness.shell.showSettings = true
        harness.shell.settingsFindChurch()
        XCTAssertFalse(harness.shell.showSettings)
        XCTAssertFalse(harness.shell.showChurchFinder, "the finder must not open while the menu is closing")
        XCTAssertTrue(harness.shell.churchHandoff.isPending)

        harness.shell.menuDidDismiss()
        XCTAssertTrue(harness.shell.showChurchFinder)
        XCTAssertFalse(harness.shell.churchHandoff.isPending)

        harness.shell.showChurchFinder = false
        harness.shell.menuDidDismiss()
        XCTAssertFalse(harness.shell.showChurchFinder, "a second dismissal does not reopen the finder")
    }

    func testAMenuThatIsStillUpDefersTheBannerRequest() throws {
        let harness = try makeHarness()
        harness.shell.showHistory = true
        harness.shell.requestChurchFinder()
        XCTAssertFalse(harness.shell.showChurchFinder)
        XCTAssertTrue(harness.shell.churchHandoff.isPending)
        harness.shell.showHistory = false
        harness.shell.menuDidDismiss()
        XCTAssertTrue(harness.shell.showChurchFinder)
    }

    func testReplayingTheTourClosesBothMenusThenReplays() throws {
        let harness = try makeHarness()
        harness.shell.showHistory = true
        harness.shell.showSettings = true
        var replayed = false
        harness.shell.settingsShowTour(replay: { replayed = true })
        XCTAssertFalse(harness.shell.showHistory)
        XCTAssertFalse(harness.shell.showSettings)
        XCTAssertTrue(replayed)
    }
}
