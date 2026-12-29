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
    /// How often at most a streaming reply's text is shown (BITB-558).
    nonisolated static let publishInterval: TimeInterval = 0.1

    var inputText = ""
    private(set) var messages: [ChatMessage] = []
    private(set) var isStreaming = false
    private(set) var errorMessage: String?
    private(set) var isSessionLimitReached: Bool
    private(set) var currentConversationId: String?
    /// The language the server detected in the user's message when it differs from the app's
    /// (supported code, BITB-438). Cleared by a new chat, a new send, a loaded conversation, Switch
    /// and Dismiss.
    private(set) var languageSuggestion: String?
    /// The church-finder banner and inline card (BITB-439); offered once per chat, in memory (BITB-553).
    private(set) var churchPrompt = ChurchPrompt()
    /// BITB-531: the AI permission sheet is up because a send is waiting for it.
    private(set) var showsAIConsent = false

    @ObservationIgnored private let api: any ChatAPI
    @ObservationIgnored private let store: any ConversationStoring
    @ObservationIgnored private let preferences: any ChatPreferences
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let makeID: () -> String
    @ObservationIgnored private let finalizeRetryDelay: TimeInterval
    @ObservationIgnored private let publishInterval: TimeInterval
    @ObservationIgnored private let deviceRegion: () -> String?
    /// Replaces the real 10 s wait of the rating controls; tests only (nil keeps the real wait).
    @ObservationIgnored private let feedbackSleeper: ((TimeInterval) async throws -> Void)?
    /// One rating-controls model per assistant message, kept here (not in the row view) so a
    /// pending rating survives the row being recycled while the user scrolls.
    @ObservationIgnored private var feedbackModels: [String: FeedbackViewModel] = [:]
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
        finalizeRetryDelay: TimeInterval = 1.5,
        deviceRegion: @escaping () -> String? = { Locale.current.region?.identifier },
        feedbackSleeper: ((TimeInterval) async throws -> Void)? = nil,
        publishInterval: TimeInterval = ChatViewModel.publishInterval
    ) {
        self.publishInterval = publishInterval
        self.feedbackSleeper = feedbackSleeper
        self.finalizeRetryDelay = finalizeRetryDelay
        self.deviceRegion = deviceRegion
        self.api = api
        self.store = store
        self.preferences = preferences
        self.now = now
        self.makeID = makeID
        preferences.expireStaleSession()
        self.isSessionLimitReached = preferences.interactionCount >= preferences.sessionMaxRequests
    }

    var canSend: Bool {
        let trimmed = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        return !trimmed.isEmpty && !isStreaming && !isSessionLimitReached
    }

    /// The follow-up chips for the latest turn (BITB-438): the follow-ups of the last message when
    /// it is a finished, normal assistant reply. They live on the message, so they are cleared by a
    /// new send (the last message is then the user's) and a new chat, and a loaded conversation
    /// shows the ones stored with its latest answer. There are none at the message limit.
    var followUps: [String] {
        guard !isSessionLimitReached,
              let last = messages.last, last.role == .assistant, last.kind == .normal, !last.isStreaming else {
            return []
        }
        return last.followUps
    }

    /// Whether the chips belong under the message at `index` (the view-facing visibility rule).
    func showsFollowUps(at index: Int) -> Bool {
        guard messages.indices.contains(index) else { return false }
        return FollowUpChips.shouldShow(
            index: index,
            lastIndex: messages.count - 1,
            role: messages[index].role,
            isLoading: isStreaming,
            isSessionLimitReached: isSessionLimitReached,
            followUps: followUps
        )
    }

    // MARK: Actions

    /// Starts a send in the background (UI entry point).
    func send() {
        refreshSessionState()
        guard canSend, !sendPending else { return }
        // BITB-531: ask before any chat text leaves the device; the input keeps the text.
        guard preferences.aiProcessingAllowed else {
            showsAIConsent = true
            return
        }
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

    /// Allow on the permission sheet: stores it and sends the waiting message once (BITB-531).
    func allowAIProcessing() {
        guard showsAIConsent else { return }
        preferences.setAIProcessingAllowed(true)
        showsAIConsent = false
        send()
    }

    /// Not now, or a swipe down: nothing is sent and the text stays in the input.
    func declineAIConsent() {
        showsAIConsent = false
    }

    /// Sends a starter-question chip as a message (BITB-437): the chip's text replaces whatever is
    /// in the input and goes through the normal send path, which clears the input again.
    func sendPrompt(_ text: String) {
        refreshSessionState()
        guard !isStreaming, !isSessionLimitReached, !sendPending else { return }
        inputText = text
        send()
    }

    /// Sends a follow-up chip's text as the next message (BITB-438), under the same guards as
    /// `sendPrompt`: not while streaming, at the session limit, or with a send already pending.
    func sendFollowUp(_ text: String) {
        guard FollowUpChips.followUpsEnabled else { return }
        sendPrompt(text)
    }

    /// Hides the language-switch banner without changing anything.
    func dismissLanguageSuggestion() {
        languageSuggestion = nil
    }

    /// Switch on the banner (BITB-438): applies the suggested language like the header language
    /// picker and starts a new chat, as a language change does on Android (BITB-331). Returns true
    /// when the language was switched.
    @discardableResult
    func acceptLanguageSuggestion(applying apply: (String) -> Void) -> Bool {
        guard let code = languageSuggestion else { return false }
        apply(code)
        startNewChat()
        return true
    }

    /// A choice in the header language sheet or the Settings picker (BITB-445); "" follows the
    /// device. A new chat starts only when the language in effect changes (BITB-331). The reset
    /// lives here, not in an observer: `RootView` rebuilds on a language change, and launch must
    /// never reset the session. Returns true when a new chat was started.
    @discardableResult
    func selectLanguage(_ selection: String, in preferences: AppPreferences) -> Bool {
        guard selection != preferences.languageSelection else { return false }
        let previousCode = preferences.languageCode
        preferences.applyLanguageSelection(selection)
        guard preferences.languageCode != previousCode else { return false }
        startNewChat()
        return true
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
        discardFeedbackModels()
        messages = []
        currentConversationId = nil
        errorMessage = nil
        languageSuggestion = nil
        showsAIConsent = false
        isStreaming = false
        inputText = ""
        preferences.resetSession()
        isSessionLimitReached = false
        churchPrompt.reset()
    }

    /// The church finder was opened from the banner, the inline card or the menu (Android `openChurchFinder`).
    func openChurchFinder() {
        churchPrompt.open()
    }

    /// The close button on the banner or the inline card (Android `dismissChurchFinderBanner`).
    func dismissChurchFinder() {
        churchPrompt.dismiss()
    }

    /// Non-destructive session reset after the limit (BITB-156): the thread stays visible.
    func continueSession() {
        preferences.resetSession()
        isSessionLimitReached = false
        errorMessage = nil
    }

    /// BITB-471: drops a count whose last message is an hour or more old and brings the limit state
    /// in line with the stored count. Called on foreground, before every send and, while the limit
    /// screen is up, once a minute.
    func refreshSessionState() {
        preferences.expireStaleSession()
        let reached = preferences.interactionCount >= preferences.sessionMaxRequests
        if reached != isSessionLimitReached {
            isSessionLimitReached = reached
        }
    }

    /// BITB-471: reads the server's per-session limit (`GET /config`). On any failure the current
    /// value (10 until a fetch succeeds) stays.
    func loadServerLimit() async {
        guard let config = try? await api.serverConfig(),
              let limit = config.chat?.sessionMaxRequests else { return }
        preferences.setSessionMaxRequests(limit)
        // Mid-reply the end of the stream applies the limit, with its notice.
        if !isStreaming { refreshSessionState() }
    }

    func loadConversation(id: String) {
        generation += 1
        currentTask?.cancel()
        discardFeedbackModels()
        isStreaming = false
        errorMessage = nil
        languageSuggestion = nil
        showsAIConsent = false
        // BITB-553: a saved chat is not offered the church finder.
        churchPrompt.endOffer()
        currentConversationId = id
        messages = (try? store.messages(conversationId: id)) ?? []
    }

    /// Sends one message and consumes the reply stream to the end.
    func perform(_ rawText: String) async {
        let text = rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        refreshSessionState()
        guard !text.isEmpty, !isStreaming, !isSessionLimitReached,
              preferences.aiProcessingAllowed else { return }
        errorMessage = nil
        languageSuggestion = nil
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
        // BITB-255: local crisis contacts by country; a pick in the crisis card wins over the device.
        let regionChoice = CrisisCardModel.requestRegion(
            override: preferences.crisisRegionOverride,
            deviceRegion: deviceRegion()
        )
        let startedAt = now()
        let request = ChatRequest(
            message: text,
            sessionId: preferences.currentSessionId(),
            conversationHistory: history,
            preferredTranslation: translation.isEmpty ? nil : translation,
            includeSearch: true,
            language: preferences.languageCode,
            region: regionChoice.region,
            regionOverride: regionChoice.isOverride,
            supportsCrisisCard: true
        )

        var accumulated = ""
        var citations: [CitationSpan] = []
        var followUps: [String] = []
        var messageId: String?
        var modelUsed: String?
        var versesCited: [String] = []
        var crisis: CrisisResources?
        var contextVerses: [Verse] = []
        var resolvedVerses: [Verse] = []
        var completed = false
        var failure: Error?
        var errorEvent: StreamError?
        var stoppedByUser = false
        let publisher = StreamPublisher(interval: publishInterval, now: now)

        do {
            let stream = try await api.streamChat(request)
            for try await event in stream {
                if myGeneration != generation { break }
                switch event {
                case .metadata(let metadata):
                    messageId = metadata.messageId.isEmpty ? nil : metadata.messageId
                    modelUsed = metadata.model.isEmpty ? nil : metadata.model
                    contextVerses = VerseList.unique(contextVerses + metadata.verses)
                    languageSuggestion = LanguageSuggestion.visibleCode(
                        suggestion: metadata.languageSuggestion,
                        currentLanguage: preferences.languageCode
                    )
                    updateMessage(assistantId) {
                        $0.serverMessageId = messageId
                        $0.modelUsed = modelUsed
                        $0.contextVerses = contextVerses
                    }
                case .content(let chunk):
                    accumulated += chunk.text
                    if chunk.done { completed = true }
                    if !chunk.verses.isEmpty {
                        contextVerses = VerseList.unique(contextVerses + chunk.verses)
                    }
                    let text = accumulated
                    let verses = contextVerses
                    publisher.offer(hasText: !text.isEmpty) { [weak self] in
                        // Never into another thread or a newer send.
                        guard let self = self, myGeneration == self.generation else { return }
                        self.updateMessage(assistantId) {
                            $0.content = text
                            $0.contextVerses = verses
                        }
                    }
                case .completion(let completion):
                    // Nothing older may land on top of a corrected message.
                    publisher.flush()
                    if let corrected = completion.correctedMessage, !corrected.isEmpty {
                        accumulated = corrected
                    }
                    citations = completion.citations ?? []
                    followUps = completion.followUps
                    versesCited = completion.versesCited
                    resolvedVerses = VerseList.unique(completion.resolvedVerses)
                    completed = true
                    updateMessage(assistantId) {
                        $0.content = accumulated
                        $0.citations = citations
                        $0.followUps = followUps
                        $0.versesCited = versesCited
                        $0.resolvedVerses = resolvedVerses
                    }
                case .crisisResources(let card):
                    // BITB-255: the card is the first event of a crisis turn. It lives on the
                    // message, so it survives a stop or a later stream error. The reply text is
                    // never replaced by it: the answer still shows when the card is empty.
                    crisis = card
                    updateMessage(assistantId) { $0.crisis = card }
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

        // Everything received is shown before anything else happens (finalize can take a while). A
        // stale task's waiting publish does nothing.
        publisher.flush()

        // A stale task (the thread was switched or a newer send began) only saves its partial
        // text to its own conversation; it never touches the visible state or the counters.
        if myGeneration != generation {
            saveAbandoned(
                assistantId: assistantId,
                content: accumulated,
                citations: citations,
                followUps: followUps,
                createdAt: assistantCreatedAt,
                conversationId: conversationId,
                serverMessageId: messageId,
                modelUsed: modelUsed,
                versesCited: versesCited,
                crisis: crisis,
                resolvedVerses: resolvedVerses,
                contextVerses: contextVerses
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
            if accumulated.unicodeScalars.count <= ChatViewModel.maxFinalizeAssistantChars
                && preferences.aiProcessingAllowed {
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
                    conversationId: conversationId,
                    serverMessageId: messageId,
                    modelUsed: modelUsed,
                    versesCited: versesCited,
                    crisis: crisis,
                    resolvedVerses: resolvedVerses,
                    contextVerses: contextVerses
                )
                return
            }
            if let result = recovered {
                if let corrected = result.correctedMessage, !corrected.isEmpty {
                    accumulated = corrected
                }
                citations = result.citations ?? []
                followUps = result.followUps
                if !result.versesCited.isEmpty {
                    versesCited = result.versesCited
                }
                if !result.resolvedVerses.isEmpty {
                    resolvedVerses = VerseList.unique(result.resolvedVerses)
                }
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
        // A crisis card with no reply text is still kept: the card must never be lost.
        let hasCard = crisis != nil
        let finishedInterrupted = markInterrupted || failureText != nil
        let responseTimeMs = max(0, Int(now().timeIntervalSince(startedAt) * 1000))
        if hasContent || hasCard {
            updateMessage(assistantId) {
                $0.content = accumulated
                $0.citations = citations
                $0.followUps = followUps
                $0.isStreaming = false
                $0.isInterrupted = finishedInterrupted && hasContent
                $0.serverMessageId = messageId
                $0.modelUsed = modelUsed
                $0.versesCited = versesCited
                $0.responseTimeMs = completed ? responseTimeMs : nil
                $0.crisis = crisis
                $0.resolvedVerses = resolvedVerses
                $0.contextVerses = contextVerses
            }
            persist(
                ChatMessage(
                    id: assistantId,
                    role: .assistant,
                    content: accumulated,
                    citations: citations,
                    followUps: followUps,
                    isInterrupted: finishedInterrupted && hasContent,
                    createdAt: assistantCreatedAt,
                    serverMessageId: messageId,
                    modelUsed: modelUsed,
                    versesCited: versesCited,
                    responseTimeMs: completed ? responseTimeMs : nil,
                    crisis: crisis,
                    resolvedVerses: resolvedVerses,
                    contextVerses: contextVerses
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
            churchPrompt.recordInteraction(count: newCount)
            if newCount >= preferences.sessionMaxRequests {
                reachSessionLimit()
            }
        }
    }

    // MARK: Verses panel (BITB-429 P3)

    /// The panel's "Cited" and "All Related" lists, derived from the messages on screen, so a
    /// conversation loaded from the store shows the same panel as a live one.
    var versesPanel: VersesPanelLists {
        return VersesPanelLists.derive(from: messages)
    }

    // MARK: Feedback (BITB-042 / BITB-429 P2)

    /// True when the thumbs belong under this message: a finished, normal assistant reply that
    /// has a server id (without one the server cannot match the rating; Android hides them too).
    func canGiveFeedback(_ message: ChatMessage) -> Bool {
        guard message.role == .assistant, message.kind == .normal, !message.isStreaming else { return false }
        guard let serverId = message.serverMessageId else { return false }
        return !serverId.isEmpty && !message.content.isEmpty
    }

    /// The rating controls for one message, created on first use and reused afterwards.
    func feedbackModel(for message: ChatMessage) -> FeedbackViewModel {
        if let existing = feedbackModels[message.id] {
            return existing
        }
        let id = message.id
        let submit: (FeedbackSubmission) async throws -> Void = { [weak self] submission in
            guard let self = self else { throw CancellationError() }
            try await self.sendFeedback(messageId: id, submission: submission)
        }
        let model: FeedbackViewModel
        if let sleeper = feedbackSleeper {
            model = FeedbackViewModel(recorded: message.feedbackRating, sleeper: sleeper, submit: submit)
        } else {
            model = FeedbackViewModel(recorded: message.feedbackRating, submit: submit)
        }
        feedbackModels[id] = model
        return model
    }

    /// Sends one rating (`POST /api/v1/feedback`) and, once the server accepted it, stores it on
    /// the message so the thumbs stay locked after a relaunch. Throws when it was not recorded.
    func sendFeedback(messageId: String, submission: FeedbackSubmission) async throws {
        guard let index = messages.firstIndex(where: { $0.id == messageId }) else {
            throw CancellationError()
        }
        let assistant = messages[index]
        guard let serverId = assistant.serverMessageId, !serverId.isEmpty else {
            throw APIError.invalidResponse
        }
        let question = messages[..<index].last(where: { $0.role == .user && $0.kind == .normal })?.content ?? ""
        let conversationId = currentConversationId
        let request = FeedbackRequest(
            messageId: serverId,
            rating: submission.rating,
            userMessage: question,
            assistantResponse: assistant.content,
            comment: submission.comment,
            reason: submission.reason?.rawValue,
            versesCited: assistant.versesCited,
            modelUsed: assistant.modelUsed,
            responseTimeMs: assistant.responseTimeMs,
            sessionId: preferences.currentSessionId()
        )
        try await api.submitFeedback(request)
        updateMessage(messageId) { $0.feedbackRating = submission.rating }
        // Persist the message as it is now, not the copy from before the request: a crisis card
        // refresh may have landed meanwhile. When the thread was switched away the copy is all we have.
        var recorded = messages.first(where: { $0.id == messageId }) ?? assistant
        recorded.feedbackRating = submission.rating
        if let conversationId = conversationId {
            persist(recorded, conversationId: conversationId)
        }
    }

    private func discardFeedbackModels() {
        for model in feedbackModels.values {
            model.cancelAll()
        }
        feedbackModels = [:]
    }

    // MARK: Crisis card (BITB-255 / BITB-429 P2)

    /// UI entry point: the user picked a country in the card's picker.
    func chooseCrisisCountry(messageId: String, code: String) {
        Task { await self.selectCrisisCountry(messageId: messageId, code: code) }
    }

    /// Stores the pick for the next message (`region` + `region_override`) and swaps the card on
    /// screen for the one the server returns for that country. When the refresh fails the old card
    /// stays; the card's own note says the new country applies from the next message.
    func selectCrisisCountry(messageId: String, code: String) async {
        preferences.setCrisisRegionOverride(code)
        guard let target = messages.first(where: { $0.id == messageId }),
              let current = target.crisis, !target.isStreaming else { return }
        let conversationId = currentConversationId
        let fresh: CrisisResources
        do {
            fresh = try await api.crisisResources(CrisisResourcesRequest(
                country: code,
                language: preferences.languageCode,
                kind: current.kind
            ))
        } catch {
            return
        }
        updateMessage(messageId) { $0.crisis = fresh }
        if let conversationId = conversationId,
           let updated = messages.first(where: { $0.id == messageId }), !updated.isStreaming {
            persist(updated, conversationId: conversationId)
        }
    }

    // MARK: Internals

    /// The "take a break" text shown with the two buttons at the limit.
    var sessionLimitNotice: String {
        return L10n.sessionLimit(preferences.sessionMaxRequests)
    }

    private func reachSessionLimit() {
        guard !isSessionLimitReached else { return }
        // No message is added to the thread: the notice is part of the banner that replaces the
        // input bar, so the list does not have to move to show it (BITB-554).
        isSessionLimitReached = true
    }

    private func saveAbandoned(
        assistantId: String,
        content: String,
        citations: [CitationSpan],
        followUps: [String],
        createdAt: Date,
        conversationId: String,
        serverMessageId: String?,
        modelUsed: String?,
        versesCited: [String],
        crisis: CrisisResources?,
        resolvedVerses: [Verse],
        contextVerses: [Verse]
    ) {
        // Never store a half-received machine trailer.
        let cleaned = AnswerTrailer.strip(content)
        guard !cleaned.isEmpty || crisis != nil else { return }
        persist(
            ChatMessage(
                id: assistantId,
                role: .assistant,
                content: cleaned,
                citations: citations,
                followUps: followUps,
                isInterrupted: !cleaned.isEmpty,
                createdAt: createdAt,
                serverMessageId: serverMessageId,
                modelUsed: modelUsed,
                versesCited: versesCited,
                crisis: crisis,
                resolvedVerses: resolvedVerses,
                contextVerses: contextVerses
            ),
            conversationId: conversationId
        )
        try? store.touch(conversationId: conversationId, at: now())
    }

    /// One `chat/finalize` attempt plus one silent retry after a short delay.
    private func recoverCompletion(_ request: FinalizeRequest) async -> FinalizeResult? {
        for attempt in 0..<ChatViewModel.finalizeAttempts {
            // BITB-531: permission may have been withdrawn since the reply started.
            guard preferences.aiProcessingAllowed else { return nil }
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
