import Foundation
import VoxQuietaCore

/// One message in the chat thread. Mirrors Android `domain/models/Message.kt`.
struct ChatMessage: Identifiable, Equatable {
    enum Role: String {
        case user
        case assistant
    }

    /// `normal` messages are persisted and sent back as history; the others are local notices.
    enum Kind: Equatable {
        case normal
        case error
        case notice
    }

    let id: String
    var role: Role
    var content: String
    /// Server citation spans for this reply; empty means plain text.
    var citations: [CitationSpan]
    var followUps: [String]
    var isStreaming: Bool
    var isInterrupted: Bool
    var kind: Kind
    var createdAt: Date

    init(
        id: String,
        role: Role,
        content: String,
        citations: [CitationSpan] = [],
        followUps: [String] = [],
        isStreaming: Bool = false,
        isInterrupted: Bool = false,
        kind: Kind = .normal,
        createdAt: Date = Date()
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.citations = citations
        self.followUps = followUps
        self.isStreaming = isStreaming
        self.isInterrupted = isInterrupted
        self.kind = kind
        self.createdAt = createdAt
    }
}

/// A row in the conversation list.
struct ConversationSummary: Identifiable, Equatable {
    let id: String
    var title: String
    var updatedAt: Date
}

/// What the verse sheet needs to look up one tapped citation.
struct VerseTarget: Identifiable, Equatable {
    let book: String
    let chapter: Int
    let verse: Int
    let verseEnd: Int?
    /// The text exactly as it appeared in the message (already in the user's language).
    let title: String

    var id: String {
        return "\(book)|\(chapter)|\(verse)|\(verseEnd ?? 0)"
    }

    var lastVerse: Int {
        if let end = verseEnd, end >= verse {
            return end
        }
        return verse
    }
}
