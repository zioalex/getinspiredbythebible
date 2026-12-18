import Foundation
import SwiftData
import VoxQuietaCore

/// Persistence the chat flow depends on. Mirrors Android's repository over Room.
@MainActor
protocol ConversationStoring: AnyObject {
    func conversations() throws -> [ConversationSummary]
    func messages(conversationId: String) throws -> [ChatMessage]
    func createConversation(id: String, title: String, at date: Date) throws
    func save(_ message: ChatMessage, conversationId: String) throws
    func touch(conversationId: String, at date: Date) throws
    func deleteConversation(id: String) throws
}

@MainActor
final class SwiftDataConversationStore: ConversationStoring {
    private let context: ModelContext
    /// Keeps the container alive for as long as the store uses its context.
    private let container: ModelContainer

    init(container: ModelContainer) {
        self.container = container
        self.context = container.mainContext
    }

    /// An on-disk or in-memory container for the two record types.
    static func makeContainer(inMemory: Bool) throws -> ModelContainer {
        let configuration = ModelConfiguration(isStoredInMemoryOnly: inMemory)
        return try ModelContainer(
            for: StoredConversation.self,
            StoredMessage.self,
            configurations: configuration
        )
    }

    func conversations() throws -> [ConversationSummary] {
        let descriptor = FetchDescriptor<StoredConversation>(
            sortBy: [SortDescriptor(\.updatedAt, order: .reverse)]
        )
        return try context.fetch(descriptor).map { record in
            ConversationSummary(id: record.id, title: record.title, updatedAt: record.updatedAt)
        }
    }

    func messages(conversationId: String) throws -> [ChatMessage] {
        return try storedMessages(conversationId: conversationId).map { record in
            ChatMessage(
                id: record.id,
                role: ChatMessage.Role(rawValue: record.role) ?? .assistant,
                content: record.content,
                citations: Self.decode([CitationSpan].self, from: record.citationsJSON) ?? [],
                followUps: Self.decode([String].self, from: record.followUpsJSON) ?? [],
                isStreaming: false,
                isInterrupted: record.isInterrupted,
                kind: .normal,
                createdAt: record.createdAt,
                serverMessageId: record.serverMessageId,
                modelUsed: record.modelUsed,
                versesCited: Self.decode([String].self, from: record.versesCitedJSON) ?? [],
                responseTimeMs: record.responseTimeMs,
                feedbackRating: record.feedbackRating.flatMap { FeedbackRating(rawValue: $0) },
                crisis: Self.decode(CrisisResources.self, from: record.crisisJSON),
                resolvedVerses: Self.decode([Verse].self, from: record.resolvedVersesJSON) ?? [],
                contextVerses: Self.decode([Verse].self, from: record.contextVersesJSON) ?? []
            )
        }
    }

    func createConversation(id: String, title: String, at date: Date) throws {
        context.insert(StoredConversation(id: id, title: title, createdAt: date, updatedAt: date))
        try context.save()
    }

    func save(_ message: ChatMessage, conversationId: String) throws {
        let target = message.id
        var lookup = FetchDescriptor<StoredMessage>(predicate: #Predicate<StoredMessage> { $0.id == target })
        lookup.fetchLimit = 1
        let citations = Self.encode(message.citations)
        let followUps = Self.encode(message.followUps)
        let versesCited = Self.encode(message.versesCited)
        let crisis = Self.encodeValue(message.crisis)
        let resolvedVerses = Self.encode(message.resolvedVerses)
        let contextVerses = Self.encode(message.contextVerses)
        let feedback = message.feedbackRating?.rawValue
        if let existing = try context.fetch(lookup).first {
            existing.content = message.content
            existing.citationsJSON = citations
            existing.followUpsJSON = followUps
            existing.isInterrupted = message.isInterrupted
            existing.serverMessageId = message.serverMessageId
            existing.modelUsed = message.modelUsed
            existing.versesCitedJSON = versesCited
            existing.responseTimeMs = message.responseTimeMs
            existing.feedbackRating = feedback
            existing.crisisJSON = crisis
            existing.resolvedVersesJSON = resolvedVerses
            existing.contextVersesJSON = contextVerses
        } else {
            let ordinal = try storedMessages(conversationId: conversationId).count
            context.insert(StoredMessage(
                id: message.id,
                conversationId: conversationId,
                ordinal: ordinal,
                role: message.role.rawValue,
                content: message.content,
                citationsJSON: citations,
                followUpsJSON: followUps,
                isInterrupted: message.isInterrupted,
                createdAt: message.createdAt,
                serverMessageId: message.serverMessageId,
                modelUsed: message.modelUsed,
                versesCitedJSON: versesCited,
                responseTimeMs: message.responseTimeMs,
                feedbackRating: feedback,
                crisisJSON: crisis,
                resolvedVersesJSON: resolvedVerses,
                contextVersesJSON: contextVerses
            ))
        }
        try context.save()
    }

    func touch(conversationId: String, at date: Date) throws {
        if let record = try storedConversation(id: conversationId) {
            record.updatedAt = date
            try context.save()
        }
    }

    func deleteConversation(id: String) throws {
        for record in try storedMessages(conversationId: id) {
            context.delete(record)
        }
        if let conversation = try storedConversation(id: id) {
            context.delete(conversation)
        }
        try context.save()
    }

    // MARK: Internals

    private func storedMessages(conversationId: String) throws -> [StoredMessage] {
        let target = conversationId
        let descriptor = FetchDescriptor<StoredMessage>(
            predicate: #Predicate<StoredMessage> { $0.conversationId == target },
            sortBy: [SortDescriptor(\.ordinal)]
        )
        return try context.fetch(descriptor)
    }

    private func storedConversation(id: String) throws -> StoredConversation? {
        let target = id
        var descriptor = FetchDescriptor<StoredConversation>(
            predicate: #Predicate<StoredConversation> { $0.id == target }
        )
        descriptor.fetchLimit = 1
        return try context.fetch(descriptor).first
    }

    private static func encode<T: Encodable>(_ value: [T]) -> String? {
        if value.isEmpty { return nil }
        guard let data = try? JSONEncoder().encode(value) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func encodeValue<T: Encodable>(_ value: T?) -> String? {
        guard let value = value, let data = try? JSONEncoder().encode(value) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    /// A corrupt or missing blob decodes to nil, so the message degrades to plain text.
    private static func decode<T: Decodable>(_ type: T.Type, from json: String?) -> T? {
        guard let json = json, let data = json.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode(type, from: data)
    }
}
