import Foundation

/// One prior turn sent as conversation history. Mirrors Android `ConversationMessageDto`.
public struct ConversationMessage: Codable, Equatable, Sendable {
    public var role: String
    public var content: String
    /// Chips shown under an assistant message (BITB-254); omitted when nil.
    public var followUps: [String]?

    public init(role: String, content: String, followUps: [String]? = nil) {
        self.role = role
        self.content = content
        self.followUps = followUps
    }

    enum CodingKeys: String, CodingKey {
        case role, content
        case followUps = "follow_ups"
    }
}

/// Body of `POST /api/v1/chat/stream` and `POST /api/v1/chat`. Mirrors Android `ChatRequestDto`.
public struct ChatRequest: Codable, Equatable, Sendable {
    public var message: String
    public var conversationHistory: [ConversationMessage]
    public var preferredTranslation: String?
    public var includeSearch: Bool
    public var sessionId: String
    public var language: String?
    /// ISO 3166-1 alpha-2 used to pick local crisis contacts; omitted when unknown.
    public var region: String?
    /// True only when the user picked a country in the crisis card's picker.
    public var regionOverride: Bool
    /// This client renders the structured crisis card. Always true.
    public var supportsCrisisCard: Bool

    public init(
        message: String,
        sessionId: String,
        conversationHistory: [ConversationMessage] = [],
        preferredTranslation: String? = nil,
        includeSearch: Bool = true,
        language: String? = nil,
        region: String? = nil,
        regionOverride: Bool = false,
        supportsCrisisCard: Bool = true
    ) {
        self.message = message
        self.sessionId = sessionId
        self.conversationHistory = conversationHistory
        self.preferredTranslation = preferredTranslation
        self.includeSearch = includeSearch
        self.language = language
        self.region = region
        self.regionOverride = regionOverride
        self.supportsCrisisCard = supportsCrisisCard
    }

    enum CodingKeys: String, CodingKey {
        case message, language, region
        case conversationHistory = "conversation_history"
        case preferredTranslation = "preferred_translation"
        case includeSearch = "include_search"
        case sessionId = "session_id"
        case regionOverride = "region_override"
        case supportsCrisisCard = "supports_crisis_card"
    }
}
