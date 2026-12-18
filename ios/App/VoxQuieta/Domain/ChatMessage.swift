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
    /// The server's id for this reply (the `metadata` event). Feedback needs it; nil hides the thumbs.
    var serverMessageId: String?
    /// Model that wrote the reply (`metadata.model`), sent with feedback.
    var modelUsed: String?
    /// Verse references the server reported for this reply (`completion.verses_cited`).
    var versesCited: [String]
    /// Milliseconds from sending the question to the finished reply.
    var responseTimeMs: Int?
    /// The rating already recorded for this reply; locks the thumbs once set.
    var feedbackRating: FeedbackRating?
    /// Crisis card for this reply (BITB-255); nil on a normal turn.
    var crisis: CrisisResources?
    /// Verses the server resolved for the references it cited in this reply (`completion.resolved_verses`).
    /// Feeds the "Cited" filter of the verses panel; never derived from the answer text on the phone.
    var resolvedVerses: [Verse]
    /// Verses the search returned for this reply (`scripture_context.verses`), for "All Related".
    var contextVerses: [Verse]

    init(
        id: String,
        role: Role,
        content: String,
        citations: [CitationSpan] = [],
        followUps: [String] = [],
        isStreaming: Bool = false,
        isInterrupted: Bool = false,
        kind: Kind = .normal,
        createdAt: Date = Date(),
        serverMessageId: String? = nil,
        modelUsed: String? = nil,
        versesCited: [String] = [],
        responseTimeMs: Int? = nil,
        feedbackRating: FeedbackRating? = nil,
        crisis: CrisisResources? = nil,
        resolvedVerses: [Verse] = [],
        contextVerses: [Verse] = []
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
        self.serverMessageId = serverMessageId
        self.modelUsed = modelUsed
        self.versesCited = versesCited
        self.responseTimeMs = responseTimeMs
        self.feedbackRating = feedbackRating
        self.crisis = crisis
        self.resolvedVerses = resolvedVerses
        self.contextVerses = contextVerses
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

extension VerseTarget {
    /// The target for a verse the server returned (a row of the verses panel). `book` is the
    /// English name the chapter endpoint is keyed by; the title shows the localized name.
    init(verse: Verse) {
        self.init(
            book: verse.book,
            chapter: verse.chapter,
            verse: verse.verse,
            verseEnd: nil,
            title: verse.reference
        )
    }
}
