import Foundation
import Observation
import VoxQuietaCore

/// Drives the chat screen. Mirrors the relevant parts of Android `ChatViewModel`:
/// streaming, citation spans, persistence, the BITB-023 session limit and new-session handling.
@MainActor
@Observable
final class ChatViewModel {
    /// How many prior turns are sent as history.
    static let maxHistoryMessages = 20

    var inputText = ""
    private(set) var messages: [ChatMessage] = []
    private(set) var isStreaming = false
    private(set) var errorMessage: String?
    private(set) var isSessionLimitReached: Bool
    private(set) var currentConversationId: String?

    @ObservationIgnored private let api: any ChatAPI
    @ObservationIgnored private let store: any ConversationStoring
    @ObservationIgnored private let preferences: any ChatPreferences
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let makeID: () -> String
    /// The in-flight send, kept so Stop can cancel it and tests can await it.
    @ObservationIgnored private(set) var currentTask: Task<Void, Never>?

    init(
        api: any ChatAPI,
        store: any ConversationStoring,
        preferences: any ChatPreferences,
        now: @escaping () -> Date = { Date() },
        makeID: @escaping () -> String = { UUID().uuidString }
    ) {
        self.api = api
        self.store = store
        self.preferences = preferences
        self.now = now
        self.makeID = makeID
        self.isSessionLimitReached = preferences.interactionCount >= preferences.sessionMaxRequests
    }

    var canSend: Bool {
        let trimmed = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        return !trimmed.isEmpty && !isStreaming && !isSessionLimitReached
    }

    // MARK: Actions

    /// Starts a send in the background (UI entry point).
    func send() {
        let text = inputText
        currentTask = Task { await self.perform(text) }
    }

    /// Cancels the in-flight reply; the partial text stays, marked as stopped.
    func stop() {
        currentTask?.cancel()
    }

    func dismissError() {
        errorMessage = nil
    }

    /// New conversation: clears the thread and starts a new session (fresh id, count 0).
    func startNewChat() {
        currentTask?.cancel()
        messages = []
        currentConversationId = nil
        errorMessage = nil
        isStreaming = false
        inputText = ""
        preferences.resetSession()
        isSessionLimitReached = false
    }

    /// Non-destructive session reset after the limit (BITB-156): the thread stays visible.
    func continueSession() {
        preferences.resetSession()
        isSessionLimitReached = false
        errorMessage = nil
    }

    func loadConversation(id: String) {
        currentTask?.cancel()
        isStreaming = false
        errorMessage = nil
        currentConversationId = id
        messages = (try? store.messages(conversationId: id)) ?? []
    }

    /// Sends one message and consumes the reply stream to the end.
    func perform(_ rawText: String) async {
        let text = rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, !isStreaming, !isSessionLimitReached else { return }
        errorMessage = nil
        inputText = ""

        let history = ChatViewModel.history(from: messages)
        let conversationId = ensureConversation(titleFrom: text)

        let userMessage = ChatMessage(id: makeID(), role: .user, content: text, createdAt: now())
        let assistantId = makeID()
        let placeholder = ChatMessage(
            id: assistantId,
            role: .assistant,
            content: "",
            isStreaming: true,
            createdAt: now()
        )
        messages.append(userMessage)
        messages.append(placeholder)
        persist(userMessage, conversationId: conversationId)
        isStreaming = true

        let translation = preferences.preferredTranslation
        let request = ChatRequest(
            message: text,
            sessionId: preferences.currentSessionId(),
            conversationHistory: history,
            preferredTranslation: translation.isEmpty ? nil : translation,
            includeSearch: true,
            language: preferences.languageCode,
            supportsCrisisCard: false
        )

        var accumulated = ""
        var citations: [CitationSpan] = []
        var followUps: [String] = []
        var messageId: String?
        var completed = false
        var failure: Error?
        var errorEventText: String?
        var interrupted = false

        do {
            let stream = try await api.streamChat(request)
            for try await event in stream {
                switch event {
                case .metadata(let metadata):
                    messageId = metadata.messageId.isEmpty ? nil : metadata.messageId
                case .content(let chunk):
                    accumulated += chunk.text
                    updateMessage(assistantId) { $0.content = accumulated }
                case .completion(let completion):
                    if let corrected = completion.correctedMessage, !corrected.isEmpty {
                        accumulated = corrected
                    }
                    citations = completion.citations ?? []
                    followUps = completion.followUps
                    completed = true
                    updateMessage(assistantId) {
                        $0.content = accumulated
                        $0.citations = citations
                        $0.followUps = followUps
                    }
                case .crisisResources:
                    // The request opts out of the structured card (supportsCrisisCard false), so
                    // the server writes the crisis text into the reply itself.
                    break
                case .error(let streamError):
                    errorEventText = streamError.message
                }
                if errorEventText != nil { break }
            }
            if Task.isCancelled { interrupted = true }
        } catch is CancellationError {
            interrupted = true
        } catch {
            if (error as? URLError)?.code == .cancelled {
                interrupted = true
            } else {
                failure = error
            }
        }

        // The stream ended without a completion trailer: ask the server to finish the reply.
        if !completed && failure == nil && errorEventText == nil && !interrupted && !accumulated.isEmpty {
            let finalizeRequest = FinalizeRequest(
                message: text,
                assistantText: accumulated,
                conversationHistory: history,
                preferredTranslation: request.preferredTranslation,
                language: request.language,
                sessionId: request.sessionId,
                messageId: messageId,
                reason: "eof"
            )
            if let result = try? await api.finalizeChat(finalizeRequest) {
                if let corrected = result.correctedMessage, !corrected.isEmpty {
                    accumulated = corrected
                }
                citations = result.citations ?? []
                followUps = result.followUps
            }
        }

        var limitFromServer = false
        var failureText: String?
        if let failure = failure {
            switch ChatViewModel.classify(failure) {
            case .sessionLimit:
                limitFromServer = true
            case .message(let messageText):
                failureText = messageText
            }
        } else if let eventText = errorEventText {
            failureText = eventText.isEmpty ? L10n.errorGeneric : eventText
        }

        let hasContent = !accumulated.isEmpty
        if hasContent {
            updateMessage(assistantId) {
                $0.content = accumulated
                $0.citations = citations
                $0.followUps = followUps
                $0.isStreaming = false
                $0.isInterrupted = interrupted || failureText != nil
            }
            if let finished = messages.first(where: { $0.id == assistantId }) {
                persist(finished, conversationId: conversationId)
            }
        } else {
            messages.removeAll { $0.id == assistantId }
        }
        try? store.touch(conversationId: conversationId, at: now())
        isStreaming = false

        if limitFromServer {
            preferences.setInteractionCount(preferences.sessionMaxRequests)
            reachSessionLimit()
            return
        }
        if let failureText = failureText {
            errorMessage = failureText
        }
        // A reply that finished (or arrived in part) counts as one interaction.
        if completed || hasContent {
            let newCount = preferences.interactionCount + 1
            preferences.setInteractionCount(newCount)
            if newCount >= preferences.sessionMaxRequests {
                reachSessionLimit()
            }
        }
    }

    // MARK: Internals

    private func reachSessionLimit() {
        guard !isSessionLimitReached else { return }
        isSessionLimitReached = true
        messages.append(ChatMessage(
            id: makeID(),
            role: .assistant,
            content: L10n.sessionLimit(preferences.sessionMaxRequests),
            kind: .notice,
            createdAt: now()
        ))
    }

    private func ensureConversation(titleFrom text: String) -> String {
        if let existing = currentConversationId {
            return existing
        }
        let id = makeID()
        currentConversationId = id
        try? store.createConversation(id: id, title: String(text.prefix(50)), at: now())
        return id
    }

    private func persist(_ message: ChatMessage, conversationId: String) {
        try? store.save(message, conversationId: conversationId)
    }

    private func updateMessage(_ id: String, _ change: (inout ChatMessage) -> Void) {
        guard let index = messages.firstIndex(where: { $0.id == id }) else { return }
        change(&messages[index])
    }

    /// Prior turns sent with a request: finished, non-empty, non-notice messages, most recent last.
    static func history(from messages: [ChatMessage]) -> [ConversationMessage] {
        let usable = messages.filter { message in
            return message.kind == .normal && !message.isStreaming && !message.content.isEmpty
        }
        return usable.suffix(maxHistoryMessages).map { message in
            return ConversationMessage(role: message.role.rawValue, content: message.content)
        }
    }

    enum Failure: Equatable {
        case sessionLimit
        case message(String)
    }

    /// Maps a transport or HTTP error to the user-facing outcome.
    static func classify(_ error: Error) -> Failure {
        if let api = error as? APIError {
            switch api {
            case .notConfigured:
                return .message(L10n.errorNotConfigured)
            case .invalidURL, .invalidResponse:
                return .message(L10n.errorGeneric)
            case .http(let status, let body):
                if status == 429 && body.contains("session_lifetime_limit") {
                    return .sessionLimit
                }
                if status == 403 { return .message(L10n.errorVerification) }
                if status == 429 { return .message(L10n.errorRateLimited) }
                if status >= 500 { return .message(L10n.errorServer) }
                return .message(L10n.errorGeneric)
            }
        }
        if let url = error as? URLError {
            switch url.code {
            case .notConnectedToInternet, .networkConnectionLost, .timedOut,
                 .cannotConnectToHost, .cannotFindHost, .dataNotAllowed:
                return .message(L10n.errorOffline)
            default:
                return .message(L10n.errorGeneric)
            }
        }
        return .message(L10n.errorGeneric)
    }
}
