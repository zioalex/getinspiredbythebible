import XCTest
import SwiftData
import VoxQuietaCore
@testable import VoxQuieta

/// SwiftData store tests over an in-memory container (no disk, no network).
@MainActor
final class ConversationStoreTests: XCTestCase {
    private let t0 = Date(timeIntervalSince1970: 1_700_000_000)

    private func citation() -> CitationSpan {
        return CitationSpan(text: "John 3:16", occurrence: 0, book: "John", chapter: 3, verse: 16)
    }

    func testPersistAndReloadKeepsOrderTextAndCitations() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c1", title: "Love", at: t0)
        try store.save(ChatMessage(id: "m1", role: .user, content: "Who loved?", createdAt: t0), conversationId: "c1")
        try store.save(
            ChatMessage(
                id: "m2",
                role: .assistant,
                content: "God did (John 3:16).",
                citations: [citation()],
                followUps: ["More?"],
                createdAt: t0
            ),
            conversationId: "c1"
        )

        // A second store over the same container stands in for a cold launch / offline read.
        let reloaded = try SwiftDataConversationStore(container: container).messages(conversationId: "c1")
        XCTAssertEqual(reloaded.map { $0.id }, ["m1", "m2"])
        XCTAssertEqual(reloaded[1].content, "God did (John 3:16).")
        XCTAssertEqual(reloaded[1].citations, [citation()])
        XCTAssertEqual(reloaded[1].followUps, ["More?"])
        XCTAssertEqual(reloaded[0].role, .user)
        XCTAssertTrue(reloaded[0].citations.isEmpty)
    }

    func testReloadKeepsCitationOffsets() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c1", title: "Love", at: t0)
        let span = CitationSpan(text: "John 3:16", start: 19, end: 28, occurrence: 0, book: "John", chapter: 3, verse: 16)
        try store.save(
            ChatMessage(id: "m1", role: .assistant, content: "Use `John 3:16` or John 3:16.", citations: [span], createdAt: t0),
            conversationId: "c1"
        )

        let reloaded = try SwiftDataConversationStore(container: container).messages(conversationId: "c1")
        XCTAssertEqual(reloaded.first?.citations.first?.start, 19)
        XCTAssertEqual(reloaded.first?.citations.first?.end, 28)
    }

    func testSavingTheSameMessageTwiceUpdatesItInPlace() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "c1", title: "T", at: t0)
        try store.save(ChatMessage(id: "m1", role: .assistant, content: "partial"), conversationId: "c1")
        try store.save(ChatMessage(id: "m1", role: .assistant, content: "final", isInterrupted: true), conversationId: "c1")

        let messages = try store.messages(conversationId: "c1")
        XCTAssertEqual(messages.count, 1)
        XCTAssertEqual(messages[0].content, "final")
        XCTAssertTrue(messages[0].isInterrupted)
    }

    func testConversationsAreListedNewestFirstAndTouchReorders() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "old", title: "Old", at: t0)
        try store.createConversation(id: "new", title: "New", at: t0.addingTimeInterval(100))
        XCTAssertEqual(try store.conversations().map { $0.id }, ["new", "old"])

        try store.touch(conversationId: "old", at: t0.addingTimeInterval(500))
        XCTAssertEqual(try store.conversations().map { $0.id }, ["old", "new"])
    }

    func testDeleteRemovesTheConversationAndItsMessagesOnly() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "a", title: "A", at: t0)
        try store.createConversation(id: "b", title: "B", at: t0)
        try store.save(ChatMessage(id: "a1", role: .user, content: "x"), conversationId: "a")
        try store.save(ChatMessage(id: "b1", role: .user, content: "y"), conversationId: "b")

        try store.deleteConversation(id: "a")

        XCTAssertEqual(try store.conversations().map { $0.id }, ["b"])
        XCTAssertTrue(try store.messages(conversationId: "a").isEmpty)
        XCTAssertEqual(try store.messages(conversationId: "b").map { $0.id }, ["b1"])
    }

    func testCorruptCitationBlobDegradesToPlainText() throws {
        let container = try SwiftDataConversationStore.makeContainer(inMemory: true)
        let store = SwiftDataConversationStore(container: container)
        try store.createConversation(id: "c", title: "T", at: t0)
        container.mainContext.insert(StoredMessage(
            id: "bad",
            conversationId: "c",
            ordinal: 0,
            role: "assistant",
            content: "Readable text",
            citationsJSON: "{not json",
            followUpsJSON: nil,
            isInterrupted: false,
            createdAt: t0
        ))
        try container.mainContext.save()

        let messages = try store.messages(conversationId: "c")
        XCTAssertEqual(messages.count, 1)
        XCTAssertEqual(messages[0].content, "Readable text")
        XCTAssertTrue(messages[0].citations.isEmpty)
    }

    func testConversationsViewModelListsAndDeletes() throws {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "a", title: "A", at: t0)
        try store.createConversation(id: "b", title: "B", at: t0.addingTimeInterval(10))
        let model = ConversationsViewModel(store: store)
        model.reload()
        XCTAssertEqual(model.items.map { $0.id }, ["b", "a"])

        model.delete(at: IndexSet(integer: 0))
        XCTAssertEqual(model.items.map { $0.id }, ["a"])
        model.delete(id: "a")
        XCTAssertTrue(model.items.isEmpty)
    }
}
