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

    /// The backend finalize request only accepts "web" or "android" today (extra values get a
    /// 422), and the backend must not change in the slice 2 PR. Send "web" until BITB-425 makes
    /// the server accept "ios"; then switch this one constant.
    static let serverPlatform = "web"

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

    init(correctedMessage: String? = nil, followUps: [String] = [], citations: [CitationSpan]? = nil, truncated: Bool = false) {
        self.correctedMessage = correctedMessage
        self.followUps = followUps
        self.citations = citations
        self.truncated = truncated
    }

    enum CodingKeys: String, CodingKey {
        case correctedMessage = "corrected_message"
        case followUps = "follow_ups"
        case citations, truncated
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        correctedMessage = try? container.decodeIfPresent(String.self, forKey: .correctedMessage)
        followUps = (try? container.decodeIfPresent([String].self, forKey: .followUps)) ?? []
        citations = try? container.decodeIfPresent([CitationSpan].self, forKey: .citations)
        truncated = (try? container.decodeIfPresent(Bool.self, forKey: .truncated)) ?? false
    }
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

struct ChapterVerse: Decodable, Equatable {
    let verse: Int
    let text: String
}

/// `GET /api/v1/scripture/chapter/{book}/{chapter}`.
struct ChapterResponse: Decodable, Equatable {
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
