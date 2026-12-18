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
    // BITB-429 P2: added as optional properties so an existing store migrates lightly (nil on old rows).
    /// The server's id for the reply, needed to send feedback after a relaunch.
    var serverMessageId: String?
    var modelUsed: String?
    var versesCitedJSON: String?
    var responseTimeMs: Int?
    /// "positive" or "negative" once the feedback was recorded.
    var feedbackRating: String?
    /// The crisis card payload (`CrisisResources`) as JSON.
    var crisisJSON: String?
    // BITB-429 P3: the verses behind the verses panel, as JSON (nil on rows saved before P3).
    /// `completion.resolved_verses` (the "Cited" list).
    var resolvedVersesJSON: String?
    /// `scripture_context.verses` (part of "All Related").
    var contextVersesJSON: String?

    init(
        id: String,
        conversationId: String,
        ordinal: Int,
        role: String,
        content: String,
        citationsJSON: String?,
        followUpsJSON: String?,
        isInterrupted: Bool,
        createdAt: Date,
        serverMessageId: String? = nil,
        modelUsed: String? = nil,
        versesCitedJSON: String? = nil,
        responseTimeMs: Int? = nil,
        feedbackRating: String? = nil,
        crisisJSON: String? = nil,
        resolvedVersesJSON: String? = nil,
        contextVersesJSON: String? = nil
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
        self.serverMessageId = serverMessageId
        self.modelUsed = modelUsed
        self.versesCitedJSON = versesCitedJSON
        self.responseTimeMs = responseTimeMs
        self.feedbackRating = feedbackRating
        self.crisisJSON = crisisJSON
        self.resolvedVersesJSON = resolvedVersesJSON
        self.contextVersesJSON = contextVersesJSON
    }
}
