import Foundation

/// The `metadata` event: first event of a normal stream.
public struct StreamMetadata: Equatable, Sendable {
    public var messageId: String
    public var model: String
    public var detectedTranslation: String
    public var languageSuggestion: String?
    /// Verses from `scripture_context.verses`.
    public var verses: [Verse]
}

/// A content chunk (or a legacy chunk with no `type`).
public struct StreamContent: Equatable, Sendable {
    public var text: String
    public var done: Bool
    public var verses: [Verse]
}

/// The `completion` event: the authoritative trailer of a stream.
public struct StreamCompletion: Equatable, Sendable {
    public var versesCited: [String]
    public var resolvedVerses: [Verse]
    /// When present it replaces the streamed text (post-generation grounding rewrote a quote).
    public var correctedMessage: String?
    public var corrections: [Correction]
    public var followUps: [String]
    /// Server citation spans for the text the client renders. nil when the field is absent.
    public var citations: [CitationSpan]?
}

/// An `error` event (BITB-320).
public struct StreamError: Equatable, Sendable {
    public var message: String
    public var code: String
    public var partial: Bool
    public var messageId: String
}

public enum StreamEvent: Equatable, Sendable {
    case metadata(StreamMetadata)
    case content(StreamContent)
    case completion(StreamCompletion)
    case crisisResources(CrisisResources)
    case error(StreamError)

    /// True for a content chunk flagged `done`, which ends the stream like `[DONE]` does.
    var endsStream: Bool {
        switch self {
        case .content(let chunk):
            return chunk.done
        default:
            return false
        }
    }
}
