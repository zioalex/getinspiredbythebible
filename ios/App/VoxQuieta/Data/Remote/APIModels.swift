import Foundation
import VoxQuietaCore

enum APIError: Error, Equatable {
    case notConfigured
    case invalidURL
    case invalidResponse
    case http(status: Int, body: String)
}

/// Body of `POST /api/v1/chat/finalize`: the text the client actually received when a stream
/// ended without a `completion` event. Mirrors Android `FinalizeRequestDto`.
struct FinalizeRequest: Encodable, Equatable {
    var message: String
    var assistantText: String
    var conversationHistory: [ConversationMessage]
    var preferredTranslation: String?
    var language: String?
    var sessionId: String
    var messageId: String?
    /// "eof" | "error_event" | "network_error" | "timeout" (telemetry).
    var reason: String
    var platform: String = FinalizeRequest.serverPlatform

    /// Attributes finalize metrics to this client (BITB-425).
    static let serverPlatform = "ios"

    enum CodingKeys: String, CodingKey {
        case message, language, reason, platform
        case assistantText = "assistant_text"
        case conversationHistory = "conversation_history"
        case preferredTranslation = "preferred_translation"
        case sessionId = "session_id"
        case messageId = "message_id"
    }
}

/// Response of `POST /api/v1/chat/finalize`: the same fields as a `completion` event.
struct FinalizeResult: Decodable, Equatable {
    var correctedMessage: String?
    var followUps: [String]
    var citations: [CitationSpan]?
    var truncated: Bool
    /// Same as the `completion` event, so a recovered reply fills the verses panel too.
    var versesCited: [String]
    var resolvedVerses: [Verse]

    init(
        correctedMessage: String? = nil,
        followUps: [String] = [],
        citations: [CitationSpan]? = nil,
        truncated: Bool = false,
        versesCited: [String] = [],
        resolvedVerses: [Verse] = []
    ) {
        self.correctedMessage = correctedMessage
        self.followUps = followUps
        self.citations = citations
        self.truncated = truncated
        self.versesCited = versesCited
        self.resolvedVerses = resolvedVerses
    }

    enum CodingKeys: String, CodingKey {
        case correctedMessage = "corrected_message"
        case followUps = "follow_ups"
        case citations, truncated
        case versesCited = "verses_cited"
        case resolvedVerses = "resolved_verses"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        correctedMessage = try? container.decodeIfPresent(String.self, forKey: .correctedMessage)
        followUps = (try? container.decodeIfPresent([String].self, forKey: .followUps)) ?? []
        citations = try? container.decodeIfPresent([CitationSpan].self, forKey: .citations)
        truncated = (try? container.decodeIfPresent(Bool.self, forKey: .truncated)) ?? false
        versesCited = (try? container.decodeIfPresent([String].self, forKey: .versesCited)) ?? []
        resolvedVerses = (try? container.decodeIfPresent([Verse].self, forKey: .resolvedVerses)) ?? []
    }
}

/// Body of `POST /api/v1/feedback`. Mirrors Android `FeedbackRequestDto` plus the BITB-398 context
/// fields (`verses_cited`, `model_used`, `response_time_ms`, `session_id`). Optional fields that
/// are nil are left out of the JSON; `scripts/test_ios_parity_contract.py` checks every key
/// against `docs/parity/openapi.json`.
struct FeedbackRequest: Encodable, Equatable {
    /// Server limits from the OpenAPI schema; longer text is cut so the request is never rejected.
    static let maxMessageIdLength = 128
    static let maxUserMessageLength = 2000
    static let maxAssistantResponseLength = 20000
    static let maxCommentLength = 2000
    static let maxReasonLength = 40
    static let maxVersesCited = 50
    static let maxVerseLength = 100
    static let maxModelLength = 100
    static let maxSessionIdLength = 128

    var messageId: String
    var rating: FeedbackRating
    var userMessage: String
    var assistantResponse: String
    var comment: String?
    var reason: String?
    var versesCited: [String]?
    var modelUsed: String?
    var responseTimeMs: Int?
    var sessionId: String?

    init(
        messageId: String,
        rating: FeedbackRating,
        userMessage: String,
        assistantResponse: String,
        comment: String? = nil,
        reason: String? = nil,
        versesCited: [String]? = nil,
        modelUsed: String? = nil,
        responseTimeMs: Int? = nil,
        sessionId: String? = nil
    ) {
        self.messageId = FeedbackRequest.clip(messageId, FeedbackRequest.maxMessageIdLength)
        self.rating = rating
        self.userMessage = FeedbackRequest.clip(userMessage, FeedbackRequest.maxUserMessageLength)
        self.assistantResponse = FeedbackRequest.clip(assistantResponse, FeedbackRequest.maxAssistantResponseLength)
        self.comment = FeedbackRequest.clipped(comment, FeedbackRequest.maxCommentLength)
        // The reason belongs to a negative rating only.
        self.reason = rating == .negative ? FeedbackRequest.clipped(reason, FeedbackRequest.maxReasonLength) : nil
        let clippedVerses: [String] = (versesCited ?? [])
            .map { FeedbackRequest.clip($0, FeedbackRequest.maxVerseLength) }
            .filter { !$0.isEmpty }
        if clippedVerses.isEmpty {
            self.versesCited = nil
        } else {
            self.versesCited = Array(clippedVerses.prefix(FeedbackRequest.maxVersesCited))
        }
        self.modelUsed = FeedbackRequest.clipped(modelUsed, FeedbackRequest.maxModelLength)
        if let elapsed = responseTimeMs, elapsed >= 0 {
            self.responseTimeMs = elapsed
        } else {
            self.responseTimeMs = nil
        }
        self.sessionId = FeedbackRequest.clipped(sessionId, FeedbackRequest.maxSessionIdLength)
    }

    /// The backend counts code points, not grapheme clusters, so cut on unicode scalars.
    private static func clip(_ text: String, _ limit: Int) -> String {
        if text.unicodeScalars.count <= limit { return text }
        var scalars = String.UnicodeScalarView()
        scalars.append(contentsOf: text.unicodeScalars.prefix(limit))
        return String(scalars)
    }

    private static func clipped(_ text: String?, _ limit: Int) -> String? {
        guard let text = text, !text.isEmpty else { return nil }
        return clip(text, limit)
    }

    enum CodingKeys: String, CodingKey {
        case rating, comment, reason
        case messageId = "message_id"
        case userMessage = "user_message"
        case assistantResponse = "assistant_response"
        case versesCited = "verses_cited"
        case modelUsed = "model_used"
        case responseTimeMs = "response_time_ms"
        case sessionId = "session_id"
    }
}

/// Body of `POST /api/v1/crisis-resources`: a body, not a query string, so the picked country is
/// never part of the address. Mirrors Android `CrisisResourcesRequestDto`.
struct CrisisResourcesRequest: Encodable, Equatable {
    var country: String
    var language: String?
    /// "self_harm" or "threat_to_others" (the `kind` of the card being refreshed).
    var kind: String
}

/// One Bible translation from `GET /api/v1/scripture/translations`.
struct TranslationInfo: Decodable, Equatable, Identifiable {
    let code: String
    let name: String
    let language: String
    let languageCode: String

    var id: String { code }

    enum CodingKeys: String, CodingKey {
        case code, name, language
        case languageCode = "language_code"
    }
}

struct TranslationsResponse: Decodable, Equatable {
    let translations: [TranslationInfo]
}

struct ChapterVerse: Codable, Equatable {
    let verse: Int
    let text: String
}

/// `GET /api/v1/scripture/chapter/{book}/{chapter}`. Codable so the chapter cache can store it.
struct ChapterResponse: Codable, Equatable {
    let book: String
    let chapter: Int
    let verses: [ChapterVerse]
    let translation: String?
    let localizedBook: String?
    let translationName: String?

    enum CodingKeys: String, CodingKey {
        case book, chapter, verses, translation
        case localizedBook = "localized_book"
        case translationName = "translation_name"
    }
}

/// The part of `GET /config` the app reads (BITB-471): `chat.session_max_requests`.
struct ServerConfig: Decodable, Equatable {
    struct Chat: Decodable, Equatable {
        let sessionMaxRequests: Int?

        enum CodingKeys: String, CodingKey {
            case sessionMaxRequests = "session_max_requests"
        }
    }

    let chat: Chat?
}
