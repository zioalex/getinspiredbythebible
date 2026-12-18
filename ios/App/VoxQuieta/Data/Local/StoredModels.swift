import Foundation
import SwiftData

/// SwiftData record for one conversation. Mirrors Android `ConversationEntity` (Room).
@Model
final class StoredConversation {
    @Attribute(.unique) var id: String
    var title: String
    var createdAt: Date
    var updatedAt: Date

    init(id: String, title: String, createdAt: Date, updatedAt: Date) {
        self.id = id
        self.title = title
        self.createdAt = createdAt
        self.updatedAt = updatedAt
    }
}

/// SwiftData record for one finished message. Citation spans are stored as JSON and turned back
/// into `CitationSpan`s on load, so a saved reply renders its tappable verses offline. No
/// relationship is declared: the store deletes a conversation's messages explicitly.
@Model
final class StoredMessage {
    @Attribute(.unique) var id: String
    var conversationId: String
    /// Position within the conversation (insertion order).
    var ordinal: Int
    var role: String
    var content: String
    var citationsJSON: String?
    var followUpsJSON: String?
    var isInterrupted: Bool
    var createdAt: Date

    init(
        id: String,
        conversationId: String,
        ordinal: Int,
        role: String,
        content: String,
        citationsJSON: String?,
        followUpsJSON: String?,
        isInterrupted: Bool,
        createdAt: Date
    ) {
        self.id = id
        self.conversationId = conversationId
        self.ordinal = ordinal
        self.role = role
        self.content = content
        self.citationsJSON = citationsJSON
        self.followUpsJSON = followUpsJSON
        self.isInterrupted = isInterrupted
        self.createdAt = createdAt
    }
}
