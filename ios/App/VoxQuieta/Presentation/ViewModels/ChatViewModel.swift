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
    /// Longest assistant text `chat/finalize` accepts; longer replies skip it (Android parity).
    static let maxFinalizeAssistantChars = 8_000
    /// BITB-320: one attempt plus one silent retry.
    static let finalizeAttempts = 2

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
    @ObservationIgnored private let finalizeRetryDelay: TimeInterval
    /// Bumped by every send and by every thread switch (new chat, load conversation). A stream
    /// task that finds a different value when it wakes up is stale and must not touch UI state,
    /// counters or the new conversation.
    @ObservationIgnored private var generation = 0
    /// True between `send()` and the moment its task has started (double-tap guard).
    @ObservationIgnored private var sendPending = false
    /// The in-flight send, kept so Stop can cancel it and tests can await it.
    @ObservationIgnored private(set) var currentTask: Task<Void, Never>?

    init(
        api: any ChatAPI,
        store: any ConversationStoring,
        preferences: any ChatPreferences,
        now: @escaping () -> Date = { Date() },
        makeID: @escaping () -> String = { UUID().uuidString },
        finalizeRetryDelay: TimeInterval = 1.5
    ) {
        self.finalizeRetryDelay = finalizeRetryDelay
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
        guard canSend, !sendPending else { return }
        let text = inputText
        sendPending = true
        let queuedGeneration = generation
        currentTask = Task {
            self.sendPending = false
            // A new chat or another conversation was opened before this task started.
            guard queuedGeneration == self.generation else { return }
            await self.perform(text)
        }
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
        generation += 1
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
        generation += 1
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
        generation += 1
        let myGeneration = generation

        let history = ChatViewModel.history(from: messages)
        let conversationId = ensureConversation(titleFrom: text)

        let userMessage = ChatMessage(id: makeID(), role: .user, content: text, createdAt: now())
        let assistantId = makeID()
        let assistantCreatedAt = now()
        let placeholder = ChatMessage(
            id: assistantId,
            role: .assistant,
            content: "",
            isStreaming: true,
            createdAt: assistantCreatedAt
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
        var errorEvent: StreamError?
        var stoppedByUser = false

        do {
            let stream = try await api.streamChat(request)
            for try await event in stream {
                if myGeneration != generation { break }
                switch event {
                case .metadata(let metadata):
                    messageId = metadata.messageId.isEmpty ? nil : metadata.messageId
                case .content(let chunk):
                    accumulated += chunk.text
                    if chunk.done { completed = true }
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
                    errorEvent = streamError
                }
                if errorEvent != nil { break }
            }
            if Task.isCancelled { stoppedByUser = true }
        } catch is CancellationError {
            stoppedByUser = true
        } catch {
            if (error as? URLError)?.code == .cancelled {
                stoppedByUser = true
            } else {
                failure = error
            }
        }

        // A stale task (the thread was switched or a newer send began) only saves its partial
        // text to its own conversation; it never touches the visible state or the counters.
        if myGeneration != generation {
            saveAbandoned(
                assistantId: assistantId,
                content: accumulated,
                citations: citations,
                followUps: followUps,
                createdAt: assistantCreatedAt,
                conversationId: conversationId
            )
            return
        }

        // BITB-320 recovery: text arrived but there was no `completion` (EOF, `error` event, or a
        // network error / timeout after content). Keep the text and ask the server to finish it.
        let hasText = !accumulated.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        var markInterrupted = stoppedByUser
        let networkFailure = failure.map { ChatViewModel.isNetworkFailure($0) } ?? false
        if !completed && !stoppedByUser && hasText && (failure == nil || networkFailure) {
            var reason = "eof"
            if networkFailure {
                let timedOut = (failure as? URLError)?.code == .timedOut
                reason = timedOut ? "timeout" : "network_error"
            } else if errorEvent != nil {
                reason = "error_event"
            }
            var recovered: FinalizeResult?
            // The backend counts code points, not grapheme clusters (Hindi combining marks).
            if accumulated.unicodeScalars.count <= ChatViewModel.maxFinalizeAssistantChars {
                recovered = await recoverCompletion(FinalizeRequest(
                    message: text,
                    assistantText: accumulated,
                    conversationHistory: history,
                    preferredTranslation: request.preferredTranslation,
                    language: request.language,
                    sessionId: request.sessionId,
                    messageId: messageId,
                    reason: reason
                ))
            }
            if myGeneration != generation {
                saveAbandoned(
                    assistantId: assistantId,
                    content: accumulated,
                    citations: citations,
                    followUps: followUps,
                    createdAt: assistantCreatedAt,
                    conversationId: conversationId
                )
                return
            }
            if let result = recovered {
                if let corrected = result.correctedMessage, !corrected.isEmpty {
                    accumulated = corrected
                }
                citations = result.citations ?? []
                followUps = result.followUps
                markInterrupted = result.truncated
            } else {
                // Finalize failed (or was too long, or Stop): never show a leaked trailer.
                accumulated = AnswerTrailer.strip(accumulated)
                markInterrupted = true
            }
            if errorEvent?.partial == true {
                markInterrupted = true
            }
            // The failure was absorbed by the recovery: no error message.
            failure = nil
            errorEvent = nil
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
        } else if let event = errorEvent {
            failureText = event.message.isEmpty ? L10n.errorGeneric : event.message
            if event.partial { markInterrupted = true }
        }

        let hasContent = !accumulated.isEmpty
        let finishedInterrupted = markInterrupted || failureText != nil
        if hasContent {
            updateMessage(assistantId) {
                $0.content = accumulated
                $0.citations = citations
                $0.followUps = followUps
                $0.isStreaming = false
                $0.isInterrupted = finishedInterrupted
            }
            persist(
                ChatMessage(
                    id: assistantId,
                    role: .assistant,
                    content: accumulated,
                    citations: citations,
                    followUps: followUps,
                    isInterrupted: finishedInterrupted,
                    createdAt: assistantCreatedAt
                ),
                conversationId: conversationId
            )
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

    private func saveAbandoned(
        assistantId: String,
        content: String,
        citations: [CitationSpan],
        followUps: [String],
        createdAt: Date,
        conversationId: String
    ) {
        // Never store a half-received machine trailer.
        let cleaned = AnswerTrailer.strip(content)
        guard !cleaned.isEmpty else { return }
        persist(
            ChatMessage(
                id: assistantId,
                role: .assistant,
                content: cleaned,
                citations: citations,
                followUps: followUps,
                isInterrupted: true,
                createdAt: createdAt
            ),
            conversationId: conversationId
        )
        try? store.touch(conversationId: conversationId, at: now())
    }

    /// One `chat/finalize` attempt plus one silent retry after a short delay.
    private func recoverCompletion(_ request: FinalizeRequest) async -> FinalizeResult? {
        for attempt in 0..<ChatViewModel.finalizeAttempts {
            do {
                return try await api.finalizeChat(request)
            } catch {
                if Task.isCancelled { return nil }
            }
            if attempt < ChatViewModel.finalizeAttempts - 1 && finalizeRetryDelay > 0 {
                try? await Task.sleep(nanoseconds: UInt64(finalizeRetryDelay * 1_000_000_000))
                if Task.isCancelled { return nil }
            }
        }
        return nil
    }

    static func isNetworkFailure(_ error: Error) -> Bool {
        guard let url = error as? URLError else { return false }
        return url.code != .cancelled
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
    /// A user turn that never got an answer (the send failed) is dropped so the server never sees
    /// two user turns in a row. Assistant follow-ups are echoed back like Android (BITB-254).
    static func history(from messages: [ChatMessage]) -> [ConversationMessage] {
        let usable = messages.filter { message in
            return message.kind == .normal && !message.isStreaming && !message.content.isEmpty
        }
        var paired: [ChatMessage] = []
        for (index, message) in usable.enumerated() {
            if message.role == .user {
                let next = index + 1 < usable.count ? usable[index + 1] : nil
                if next?.role != .assistant { continue }
            }
            paired.append(message)
        }
        return paired.suffix(maxHistoryMessages).map { message in
            let chips = (message.role == .assistant && !message.followUps.isEmpty) ? message.followUps : nil
            return ConversationMessage(role: message.role.rawValue, content: message.content, followUps: chips)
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
                return .message(L10n.errorGeneric)
            case .invalidURL, .invalidResponse:
                return .message(L10n.errorGeneric)
            case .http(let status, let body):
                if status == 429 && body.contains("session_lifetime_limit") {
                    return .sessionLimit
                }
                if status == 403 { return .message(L10n.errorVerification) }
                // Same as Android: any other 429 reads as a server problem.
                if status == 429 || status >= 500 { return .message(L10n.errorServer) }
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
