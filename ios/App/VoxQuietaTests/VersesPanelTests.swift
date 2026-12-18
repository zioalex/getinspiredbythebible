import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// The verses panel lists, their storage on finished replies, and the new strings (BITB-429 P3).
@MainActor
final class VersesPanelTests: XCTestCase {
    private func verse(_ book: String, _ chapter: Int, _ number: Int, _ text: String = "text") -> Verse {
        return Verse(book: book, chapter: chapter, verse: number, text: text, translation: "web")
    }

    private func reply(
        _ id: String,
        resolved: [Verse] = [],
        context: [Verse] = [],
        role: ChatMessage.Role = .assistant,
        kind: ChatMessage.Kind = .normal
    ) -> ChatMessage {
        return ChatMessage(id: id, role: role, content: "answer", kind: kind, resolvedVerses: resolved, contextVerses: context)
    }

    // MARK: Lists

    func testCitedIsTheResolvedVersesAndAllRelatedAddsTheSearchContext() {
        let messages = [
            reply("m1", resolved: [verse("Psalms", 40, 12)], context: [verse("Psalms", 69, 2), verse("Psalms", 40, 12)]),
        ]
        let lists = VersesPanelLists.derive(from: messages)
        XCTAssertEqual(lists.cited.map { $0.reference }, ["Psalms 40:12"])
        XCTAssertEqual(lists.allRelated.map { $0.reference }, ["Psalms 69:2", "Psalms 40:12"])
        XCTAssertEqual(lists.allRelated.count, 2, "the count in the segment label")
    }

    func testListsAreDeduplicatedByBookChapterVerseAndKeepFirstAppearance() {
        let messages = [
            reply("m1", resolved: [verse("John", 3, 16)], context: [verse("Psalms", 23, 1)]),
            reply("m2", resolved: [verse("john", 3, 16), verse("John", 3, 17)], context: [verse("Psalms", 23, 1), verse("Psalms", 23, 2)]),
        ]
        let lists = VersesPanelLists.derive(from: messages)
        XCTAssertEqual(lists.cited.map { $0.verse }, [16, 17])
        XCTAssertEqual(lists.allRelated.map { $0.reference }, ["Psalms 23:1", "John 3:16", "Psalms 23:2", "John 3:17"])
    }

    func testTheSameChapterAndVerseInAnotherBookIsNotADuplicate() {
        let lists = VersesPanelLists.derive(from: [reply("m1", resolved: [verse("John", 3, 16), verse("1 John", 3, 16)])])
        XCTAssertEqual(lists.cited.count, 2)
    }

    func testEmptyConversationOldMessagesAndNonAnswersContributeNothing() {
        XCTAssertEqual(VersesPanelLists.derive(from: []), VersesPanelLists.empty)
        let messages = [
            reply("old"),
            reply("user", resolved: [verse("John", 3, 16)], role: .user),
            reply("notice", resolved: [verse("John", 3, 17)], kind: .notice),
        ]
        let lists = VersesPanelLists.derive(from: messages)
        XCTAssertTrue(lists.cited.isEmpty)
        XCTAssertTrue(lists.allRelated.isEmpty)
    }

    func testARowOpensTheChapterReaderWithTheEnglishBookAndTheLocalizedTitle() {
        var psalm = verse("Psalms", 40, 12)
        psalm.localizedBook = "Salmi"
        let target = VerseTarget(verse: psalm)
        XCTAssertEqual(target.book, "Psalms")
        XCTAssertEqual(target.chapter, 40)
        XCTAssertEqual(target.verse, 12)
        XCTAssertNil(target.verseEnd)
        XCTAssertEqual(target.title, "Salmi 40:12")
    }

    // MARK: Through the chat flow and the store

    private static let metadata = #"data: {"type":"metadata","message_id":"msg-1","model":"test-model","detected_translation":"web","scripture_context":{"verses":[{"book":"Psalms","chapter":40,"verse":12,"text":"innumerable evils","translation":"web"},{"book":"Psalms","chapter":69,"verse":2,"text":"I sink in deep mire","translation":"web"},{"book":"Psalms","chapter":42,"verse":11,"text":"Why are you downcast","translation":"web"}]}}"#
    private static let completion = #"data: {"type":"completion","verses_cited":["Psalms 40:12"],"resolved_verses":[{"book":"Psalms","chapter":40,"verse":12,"text":"innumerable evils","translation":"web","localized_book":"Salmi"}],"follow_ups":[]}"#

    func testAFinishedReplyKeepsBothListsAndAReloadedConversationShowsTheSamePanel() async throws {
        let api = FakeChatAPI(scripts: [.lines([
            VersesPanelTests.metadata, TestSupport.contentLine("Peace."), VersesPanelTests.completion,
        ])])
        let store = try TestSupport.makeStore()
        let model = ChatViewModel(api: api, store: store, preferences: TestSupport.makePreferences(), finalizeRetryDelay: 0)
        await model.perform("I am drowning")

        let live = model.versesPanel
        XCTAssertEqual(live.cited.map { $0.reference }, ["Salmi 40:12"])
        XCTAssertEqual(live.allRelated.map { $0.reference }, ["Psalms 40:12", "Psalms 69:2", "Psalms 42:11"])

        let conversationId = try XCTUnwrap(model.currentConversationId)
        let stored = try store.messages(conversationId: conversationId)
        XCTAssertEqual(stored[1].resolvedVerses.count, 1)
        XCTAssertEqual(stored[1].contextVerses.count, 3)
        XCTAssertTrue(stored[0].resolvedVerses.isEmpty, "the user message carries none")

        let reopened = ChatViewModel(api: FakeChatAPI(), store: store, preferences: TestSupport.makePreferences())
        reopened.loadConversation(id: conversationId)
        XCTAssertEqual(reopened.versesPanel.cited.map { $0.reference }, ["Salmi 40:12"])
        XCTAssertEqual(reopened.versesPanel.allRelated.count, 3)
    }

    func testAReplyWithoutResolvedVersesStillListsTheSearchContext() async throws {
        let api = FakeChatAPI(scripts: [.lines([VersesPanelTests.metadata, TestSupport.contentLine("Peace."), TestSupport.doneLine])])
        let model = ChatViewModel(
            api: api,
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(),
            finalizeRetryDelay: 0
        )
        await model.perform("Hello")
        XCTAssertTrue(model.versesPanel.cited.isEmpty)
        XCTAssertEqual(model.versesPanel.allRelated.count, 3)
    }

    func testARecoveredReplyFillsTheCitedList() async throws {
        let api = FakeChatAPI(scripts: [.lines([VersesPanelTests.metadata, TestSupport.contentLine("Peace")])])
        api.finalizeResult = FinalizeResult(
            correctedMessage: "Peace.",
            truncated: false,
            versesCited: ["Psalms 40:12"],
            resolvedVerses: [verse("Psalms", 40, 12), verse("Psalms", 40, 12)]
        )
        let store = try TestSupport.makeStore()
        let model = ChatViewModel(api: api, store: store, preferences: TestSupport.makePreferences(), finalizeRetryDelay: 0)
        await model.perform("I am drowning")

        XCTAssertEqual(api.finalizeRequests.count, 1)
        XCTAssertEqual(model.versesPanel.cited.map { $0.reference }, ["Psalms 40:12"])
        XCTAssertEqual(model.messages[1].versesCited, ["Psalms 40:12"])
        XCTAssertEqual(model.versesPanel.allRelated.count, 3)
        let conversationId = try XCTUnwrap(model.currentConversationId)
        XCTAssertEqual(try store.messages(conversationId: conversationId)[1].resolvedVerses.count, 1)
    }

    func testFinalizeResultDecodesTheVerseFieldsAndToleratesTheirAbsence() throws {
        let full = #"{"corrected_message":"x","follow_ups":[],"verses_cited":["John 3:16"],"resolved_verses":[{"book":"John","chapter":3,"verse":16,"text":"t"}],"truncated":false}"#
        let decoded = try JSONDecoder().decode(FinalizeResult.self, from: Data(full.utf8))
        XCTAssertEqual(decoded.versesCited, ["John 3:16"])
        XCTAssertEqual(decoded.resolvedVerses.map { $0.verse }, [16])
        let bare = try JSONDecoder().decode(FinalizeResult.self, from: Data("{}".utf8))
        XCTAssertTrue(bare.versesCited.isEmpty)
        XCTAssertTrue(bare.resolvedVerses.isEmpty)
    }

    func testStoredMessageRoundTripKeepsTheVerseLists() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "c1", title: "T", at: Date(timeIntervalSince1970: 1))
        let cited = [Verse(book: "Psalms", chapter: 40, verse: 12, text: "x", translation: "web", relevanceScore: 0.5, localizedBook: "Salmi")]
        let context = [verse("Psalms", 69, 2), verse("Psalms", 42, 11)]
        try store.save(reply("m1", resolved: cited, context: context), conversationId: "c1")
        let loaded = try XCTUnwrap(try store.messages(conversationId: "c1").first)
        XCTAssertEqual(loaded.resolvedVerses, cited)
        XCTAssertEqual(loaded.contextVerses, context)

        // Saving again with the lists cleared updates the same row.
        try store.save(reply("m1"), conversationId: "c1")
        let cleared = try XCTUnwrap(try store.messages(conversationId: "c1").first)
        XCTAssertTrue(cleared.resolvedVerses.isEmpty)
        XCTAssertTrue(cleared.contextVerses.isEmpty)
    }

    func testAnOldRowWithoutTheVerseFieldsLoadsAndContributesNothing() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c", title: "T", at: Date(timeIntervalSince1970: 1))
        container.mainContext.insert(StoredMessage(
            id: "old", conversationId: "c", ordinal: 0, role: "assistant", content: "Old reply",
            citationsJSON: nil, followUpsJSON: nil, isInterrupted: false, createdAt: Date(timeIntervalSince1970: 1)
        ))
        try container.mainContext.save()
        let loaded = try store.messages(conversationId: "c")
        XCTAssertEqual(loaded.count, 1)
        XCTAssertTrue(loaded[0].resolvedVerses.isEmpty)
        XCTAssertTrue(loaded[0].contextVerses.isEmpty)
        XCTAssertEqual(VersesPanelLists.derive(from: loaded), VersesPanelLists.empty)
    }

    func testACorruptVerseBlobDegradesToAnEmptyList() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c", title: "T", at: Date(timeIntervalSince1970: 1))
        container.mainContext.insert(StoredMessage(
            id: "bad", conversationId: "c", ordinal: 0, role: "assistant", content: "Reply",
            citationsJSON: nil, followUpsJSON: nil, isInterrupted: false, createdAt: Date(timeIntervalSince1970: 1),
            resolvedVersesJSON: "{broken", contextVersesJSON: "[1,2"
        ))
        try container.mainContext.save()
        let loaded = try XCTUnwrap(try store.messages(conversationId: "c").first)
        XCTAssertTrue(loaded.resolvedVerses.isEmpty)
        XCTAssertTrue(loaded.contextVerses.isEmpty)
    }

    // MARK: Strings, all 11 languages

    func testEveryNewStringExistsInEveryLanguage() {
        defer { LocalizedBundle.shared.select("en") }
        for code in LanguageSupport.supportedCodes {
            LocalizedBundle.shared.select(code)
            let texts = [
                L10n.verseReadChapter, L10n.versesOpen, L10n.versesTitle,
                L10n.versesFilterCited, L10n.versesEmpty, L10n.versesFilterAllRelated(7),
            ]
            for text in texts {
                XCTAssertFalse(text.isEmpty, code)
                XCTAssertFalse(text.contains("%"), "\(code): \(text)")
            }
            XCTAssertTrue(L10n.versesFilterAllRelated(7).contains("7"), code)
        }
    }

    func testEnglishWordingMatchesAndroid() {
        LocalizedBundle.shared.select("en")
        XCTAssertEqual(L10n.verseReadChapter, "Read full chapter")
        XCTAssertEqual(L10n.versesOpen, "Related verses")
        XCTAssertEqual(L10n.versesTitle, "Related Verses")
        XCTAssertEqual(L10n.versesFilterCited, "Cited")
        XCTAssertEqual(L10n.versesFilterAllRelated(4), "All Related (4)")
        XCTAssertEqual(L10n.versesEmpty, "No verses found for this filter.")
    }
}
