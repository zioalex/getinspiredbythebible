package org.voxquieta.app.presentation.viewmodels

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import org.voxquieta.app.R
import org.voxquieta.app.analytics.AnalyticsHelper
import org.voxquieta.app.data.preferences.LanguagePreferences
import org.voxquieta.app.data.preferences.LastConversationPreferences
import org.voxquieta.app.data.preferences.SessionPreferences
import org.voxquieta.app.data.preferences.ThemePreferences
import org.voxquieta.app.data.preferences.TtsPreferences
import org.voxquieta.app.data.preferences.TranslationPreferences
import org.voxquieta.app.data.remote.api.BibleApiService
import org.voxquieta.app.data.remote.mappers.toDomain
import org.voxquieta.app.data.remote.models.BookNamesResponseDto
import org.voxquieta.app.data.remote.models.ChapterResponseDto
import org.voxquieta.app.data.remote.models.ClientEventRequestDto
import org.voxquieta.app.data.remote.models.ContactSubject
import org.voxquieta.app.data.remote.models.CrisisResourcesRequestDto
import org.voxquieta.app.data.remote.models.TranslationDto
import org.voxquieta.app.domain.models.ChatRequest
import org.voxquieta.app.domain.models.Church
import org.voxquieta.app.domain.models.CrisisResources
import org.voxquieta.app.domain.models.FeedbackRating
import org.voxquieta.app.domain.models.FinalizeRequest
import org.voxquieta.app.domain.models.FinalizeResult
import org.voxquieta.app.domain.models.Message
import org.voxquieta.app.domain.models.Verse
import org.voxquieta.app.domain.repositories.ChatRepository
import org.voxquieta.app.domain.repositories.ChurchRepository
import org.voxquieta.app.domain.repositories.ContactRepository
import org.voxquieta.app.presentation.components.ContactFormState
import org.voxquieta.app.security.TurnstileManager
import org.voxquieta.app.tts.SpeechEngine
import org.voxquieta.app.tts.SpeechEvent
import org.voxquieta.app.tts.speakableChunks
import org.voxquieta.app.utils.LocaleApplier
import org.voxquieta.app.utils.normalizeBookName
import org.voxquieta.app.utils.LogCollector
import org.voxquieta.app.utils.NetworkMonitor
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onCompletion
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import retrofit2.HttpException
import timber.log.Timber
import java.io.File
import java.io.IOException
import java.io.InterruptedIOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.util.Locale
import java.util.UUID
import javax.inject.Inject

/** State of the chapter bottom sheet. */
sealed class ChapterSheetState {
    object Idle : ChapterSheetState()
    object Loading : ChapterSheetState()
    data class Success(val response: ChapterResponseDto) : ChapterSheetState()
    data class Error(val message: String) : ChapterSheetState()
}

/** State of the church-finder bottom sheet. */
sealed class ChurchFinderSheetState {
    object Idle : ChurchFinderSheetState()
    object Loading : ChurchFinderSheetState()
    data class Success(val churches: List<Church>, val location: String) : ChurchFinderSheetState()
    data class Error(val message: String) : ChurchFinderSheetState()
}

data class ChatUiState(
    val messages: List<Message> = emptyList(),
    val isLoading: Boolean = false,
    val error: String? = null,
    /** BITB-252: one-shot notice that the TTS engine never started; shown as a snackbar. */
    val speechNotice: String? = null,
    // Empty string = no explicit user preference; backend auto-detects from message text.
    val currentLocale: String = "",
    val isTurnstileReady: Boolean = false,
    /** ID of the currently active conversation; null when no conversation has started. */
    val currentConversationId: String? = null,
    /** The user's persisted theme preference: "light", "dark", or "system". */
    val themeMode: String = "system",
    /** True when the backend returns HTTP 429 with a session_lifetime_limit error. */
    val isSessionLimitReached: Boolean = false,
    /** True when loading has been in-progress for >3 s with no chunk received yet. */
    val isBackendWarming: Boolean = false,
    /** Maps message ID (local UUID) to the rating given: "positive" or "negative". */
    val feedbackGiven: Map<String, String> = emptyMap(),
    /** True while a feedback submission is in flight. */
    val isFeedbackSubmitting: Boolean = false,
    /**
     * Number of completed user↔assistant exchange rounds.
     * Incremented each time an assistant message finishes streaming without error.
     * Used to trigger the church-finder prompt at the right moment.
     */
    val interactionCount: Int = 0,
    /**
     * True once [interactionCount] reaches exactly 3 and the user hasn't
     * dismissed the church-finder banner yet. Uses == 3 (not >= 3) so the
     * banner is not re-shown after being dismissed.
     */
    val showChurchFinderBanner: Boolean = false,
    /**
     * True when the inline church-finder card should appear in the message list
     * (after 5 interactions, or immediately after the banner is dismissed via
     * "Find a Church").
     */
    val showChurchFinderInlineCard: Boolean = false,
    /**
     * Flat, deduplicated list of all [Verse] objects across every finished assistant
     * message in the current conversation.  Populated incrementally as each
     * streaming response completes.  Used by the Verses sidebar panel.
     */
    val allVerses: List<Verse> = emptyList(),
    /**
     * The Bible translation auto-detected by the backend for this conversation
     * (e.g. "ita1927" for Italian).  Populated from the SSE metadata event.
     * Used as a fallback when the user has not set an explicit preferred translation.
     */
    val detectedTranslation: String = "",
    /** True when the device has no active internet connection. */
    val isOffline: Boolean = false,
    /**
     * ISO 639-1 code of the language the backend detected the user typing in, when
     * it differs from the explicitly-selected UI locale. Non-null means show the
     * language-switch suggestion banner. Null means no banner.
     */
    val languageSuggestion: String? = null,
    /**
     * Suggested follow-up questions for the LAST assistant message only (BITB-149).
     * Populated from the completion event's `follow_ups` field; empty when suppressed
     * or on an older backend. Cleared at the start of every new turn, new chat, and
     * session reset — never persisted across those boundaries.
     */
    val followUps: List<String> = emptyList(),
    /**
     * Effective max characters allowed in a single chat message. Seeded from
     * the compiled-in [ChatViewModel.MAX_MESSAGE_LENGTH] fallback and updated
     * once GET /config resolves (BITB-075) — see [ChatViewModel.fetchConfigWithRetry].
     */
    val maxMessageLength: Int = ChatViewModel.MAX_MESSAGE_LENGTH,
    /**
     * Effective number of completed interactions after which the session ends.
     * Seeded from the compiled-in [ChatViewModel.MAX_INTERACTIONS] fallback and
     * updated once GET /config resolves (BITB-156, mirrors web useServerConfig) —
     * see [ChatViewModel.fetchConfigWithRetry]. The backend always enforces its
     * own configured limit regardless of this value.
     */
    val sessionMaxRequests: Int = ChatViewModel.MAX_INTERACTIONS,
    /**
     * Server flag for the read-aloud feature (BITB-119), from GET /config
     * `features.tts_enabled`. Fails open: stays true unless the backend explicitly
     * says false (absent field, older backend, or failed fetch all keep it on).
     */
    val ttsServerEnabled: Boolean = true,
    /** User preference "Show Listen button" (BITB-119), default on. */
    val showListenButton: Boolean = true,
    /** True once the on-device speech engine has initialised and voices can be queried. */
    val ttsEngineReady: Boolean = false,
    /** ID of the message currently being read aloud, or null. */
    val speakingMessageId: String? = null,
    /** BITB-205: ID of the message whose reading is paused (position kept), or null. */
    val pausedMessageId: String? = null,
)

@HiltViewModel
class ChatViewModel @Inject constructor(
    private val repository: ChatRepository,
    private val churchRepository: ChurchRepository,
    private val contactRepository: ContactRepository,
    val turnstileManager: TurnstileManager,
    private val languagePreferences: LanguagePreferences,
    @ApplicationContext private val context: Context,
    private val themePreferences: ThemePreferences,
    private val translationPreferences: TranslationPreferences,
    private val sessionPreferences: SessionPreferences,
    private val lastConversationPreferences: LastConversationPreferences,
    private val bibleApiService: BibleApiService,
    private val networkMonitor: NetworkMonitor,
    private val localeApplier: LocaleApplier,
    private val speechEngine: SpeechEngine,
    private val ttsPreferences: TtsPreferences,
    private val analyticsHelper: AnalyticsHelper,
) : ViewModel() {

    /** Guards reads and writes of the persisted interaction count (BITB-471). */
    private val sessionMutex = Mutex()

    companion object {
        /**
         * Pre-config fallback only (BITB-156). The effective per-session
         * interaction limit comes from the backend at runtime via
         * GET /config -> chat.session_max_requests (see
         * [ChatUiState.sessionMaxRequests], seeded from this constant and
         * updated by [fetchConfigWithRetry]). Mirrors the web fallback
         * MAX_SESSION_REQUESTS in frontend/src/lib/api.ts.
         */
        const val MAX_INTERACTIONS = 10

        /** Chapter fetch client-side timeout; mirrors the backend verse_query_timeout_s. */
        const val CHAPTER_LOAD_TIMEOUT_MS = 10_000L

        /**
         * Pre-config fallback only (BITB-075). The effective max characters
         * allowed in a single chat message comes from the backend at runtime
         * via GET /config -> chat.max_message_length (see
         * [ChatUiState.maxMessageLength], seeded from this constant and
         * updated by [fetchConfigWithRetry]). The server always enforces its
         * own configured limit regardless of this value.
         */
        const val MAX_MESSAGE_LENGTH = 500

        /**
         * Compile-time rollout gate for the BITB-149 follow-up chips (parent
         * story BITB-080): the backend emits `follow_ups` to ALL clients; the
         * Android gate is ON by default since BITB-278. Defaults to
         * [org.voxquieta.app.BuildConfig.CHAT_FOLLOW_UPS_ENABLED] (true unless
         * built with `-PchatFollowUpsEnabled=false`). Parsing in the SSE layer is
         * kept intact — this gate only suppresses *state exposure / rendering*,
         * so the flag-off contract (no chips, no empty row) is unchanged.
         * [followUpsEnabledForTest] lets unit tests exercise both gate states.
         */
        val followUpsEnabled: Boolean
            get() = followUpsEnabledForTest ?: org.voxquieta.app.BuildConfig.CHAT_FOLLOW_UPS_ENABLED

        /** Test-only override for [followUpsEnabled]; null = use the BuildConfig value. */
        @androidx.annotation.VisibleForTesting
        internal var followUpsEnabledForTest: Boolean? = null

        /** BITB-320: finalize = one attempt plus one silent retry after this delay. */
        internal const val FINALIZE_ATTEMPTS = 2
        internal const val FINALIZE_RETRY_DELAY_MS = 1_500L

        /** BITB-320: longest assistant text chat/finalize accepts; longer replies skip it (web parity). */
        internal const val MAX_FINALIZE_ASSISTANT_CHARS = 8_000
    }

    // Read the persisted theme synchronously so the very first composition (and every
    // Activity re-creation after rotation) uses the correct value.  DataStore serves
    // subsequent reads from an in-memory cache, so this blocks for < 1 ms after the
    // first cold-start disk read.  Without this, the state starts as "system" and the
    // async collect in init{} arrives one frame late, causing a brief theme flash.
    private val _uiState = MutableStateFlow(
        ChatUiState(
            themeMode = runBlocking { themePreferences.themeModeFlow.first() },
            currentLocale = languagePreferences.readInitial(),
        )
    )
    val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()

    /**
     * Exposes the currently selected BCP-47 language code as a [StateFlow].
     * Derived from [uiState] so callers don't need to map themselves.
     */
    val selectedLanguage: StateFlow<String> = _uiState
        .map { it.currentLocale }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = _uiState.value.currentLocale,
        )

    /** Available Bible translations fetched from the backend. Empty while loading or on error. */
    private val _availableTranslations = MutableStateFlow<List<TranslationDto>>(emptyList())
    val availableTranslations: StateFlow<List<TranslationDto>> = _availableTranslations.asStateFlow()

    /**
     * Book name data fetched from the backend.  Null until the first successful fetch.
     * Provides [multiWordNames] (for dynamic regex) and [localizedToEnglish] (for normalization).
     */
    private val _bookNames = MutableStateFlow<BookNamesResponseDto?>(null)
    val bookNames: StateFlow<BookNamesResponseDto?> = _bookNames.asStateFlow()

    /** Multi-word book names derived from [_bookNames], sorted longest-first (as provided by API). */
    val multiWordNames: StateFlow<List<String>> = _bookNames
        .map { it?.multiWordNames ?: emptyList() }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = emptyList(),
        )

    /** Localized-to-English book name map derived from [_bookNames]. */
    val localizedToEnglish: StateFlow<Map<String, String>> = _bookNames
        .map { it?.localizedToEnglish ?: emptyMap() }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = emptyMap(),
        )

    /**
     * The user's currently preferred translation ID (empty string = no preference),
     * scoped to the active UI language (BITB-115) so switching languages never
     * carries a stale translation choice into the new one.
     */
    @OptIn(ExperimentalCoroutinesApi::class)
    val preferredTranslation: StateFlow<String> = selectedLanguage
        .flatMapLatest { locale -> translationPreferences.preferredTranslationFlow(locale) }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.Eagerly,
            initialValue = TranslationPreferences.DEFAULT_TRANSLATION,
        )

    private val _chapterSheetState = MutableStateFlow<ChapterSheetState>(ChapterSheetState.Idle)
    val chapterSheetState: StateFlow<ChapterSheetState> = _chapterSheetState.asStateFlow()
    private var loadChapterJob: Job? = null

    private val _churchFinderSheetState = MutableStateFlow<ChurchFinderSheetState>(ChurchFinderSheetState.Idle)
    val churchFinderSheetState: StateFlow<ChurchFinderSheetState> = _churchFinderSheetState.asStateFlow()

    private val _contactFormState = MutableStateFlow<ContactFormState>(ContactFormState.Idle)
    val contactFormState: StateFlow<ContactFormState> = _contactFormState.asStateFlow()

    // Diagnostic-report submission reuses the generic submit-lifecycle states
    // from [ContactFormState] because the flow is the same: Idle → Submitting →
    // Success / Error. The bottom sheet renders a spinner, success screen or
    // inline error message based on this state.
    private val _diagnosticReportState = MutableStateFlow<ContactFormState>(ContactFormState.Idle)
    val diagnosticReportState: StateFlow<ContactFormState> = _diagnosticReportState.asStateFlow()

    /**
     * The currently running send-message coroutine. Cancelling this job interrupts
     * the SSE stream so the user can stop generation mid-response. The partial
     * assistant content collected so far is preserved by [onCompletion].
     */
    private var streamJob: Job? = null

    /** Languages already reported as `tts_unavailable` (at most once each per ViewModel). */
    private val ttsUnavailableReported = mutableSetOf<String>()

    /** Where read-aloud telemetry POSTs run (BITB-247); tests swap in their own dispatcher. */
    internal var telemetryDispatcher: CoroutineDispatcher = Dispatchers.IO

    init {
        // isTurnstileReady is true when a valid token is held OR when Turnstile has
        // errored (fail-open): the interceptor already forwards requests without a
        // token, so the backend decides whether to accept them. This prevents the
        // Turnstile widget from permanently blocking the input on widget errors.
        viewModelScope.launch {
            combine(
                turnstileManager.tokenFlow,
                turnstileManager.hasError,
            ) { token, errored -> token != null || errored }
                .collect { ready ->
                    _uiState.update { it.copy(isTurnstileReady = ready) }
                }
        }
        // Restore persisted locale on startup.
        viewModelScope.launch {
            languagePreferences.languageFlow.collect { code ->
                _uiState.update { it.copy(currentLocale = code) }
            }
        }
        // Restore persisted theme mode on startup.
        viewModelScope.launch {
            themePreferences.themeModeFlow.collect { mode ->
                _uiState.update { it.copy(themeMode = mode) }
            }
        }
        // Restore the persisted per-session interaction count so the per-session
        // message limit survives app restarts and conversation loads. The count is
        // keyed to the session lifetime (reset by startNewConversation), so we seed
        // both the counter and the limit flag from DataStore on cold start. We do
        // NOT restore the church-finder banner/inline flags: those use one-shot
        // triggers (== 3 / >= 5) and must not re-nag after a restart.
        // A count whose last message is an hour or more old is dropped first (BITB-471).
        viewModelScope.launch { syncSessionState() }
        // BITB-119: "Show Listen button" preference. The platform TextToSpeech engine is only
        // started (warmUp) while the button is enabled, so users who turned it off never bind
        // to the TTS service; turning it off also silences anything being read.
        viewModelScope.launch {
            ttsPreferences.showListenButtonFlow.collect { show ->
                _uiState.update { it.copy(showListenButton = show) }
                if (show) speechEngine.warmUp() else speechEngine.stop()
            }
        }
        viewModelScope.launch {
            speechEngine.isReady.collect { ready ->
                _uiState.update { it.copy(ttsEngineReady = ready) }
            }
        }
        viewModelScope.launch {
            speechEngine.speakingId.collect { id ->
                _uiState.update { it.copy(speakingMessageId = id) }
            }
        }
        viewModelScope.launch {
            speechEngine.pausedId.collect { id ->
                _uiState.update { it.copy(pausedMessageId = id) }
            }
        }
        // BITB-247: reading outcomes reported by the engine (completed / error / no-start timeout).
        viewModelScope.launch {
            speechEngine.events.collect { event ->
                val name = when (event) {
                    is SpeechEvent.Completed -> AnalyticsHelper.EVENT_TTS_COMPLETED
                    is SpeechEvent.Error -> AnalyticsHelper.EVENT_TTS_ERROR
                    is SpeechEvent.StartFailed -> AnalyticsHelper.EVENT_TTS_START_FAILED
                    // BITB-252: UI-only; tts_start_failed was already reported by StartFailed.
                    is SpeechEvent.GaveUp -> {
                        _uiState.update {
                            it.copy(speechNotice = context.getString(R.string.tts_engine_no_response))
                        }
                        null
                    }
                }
                if (name != null) {
                    reportTtsEvent(name, speechLanguage(_uiState.value.currentLocale))
                }
            }
        }
        // BITB-119: count devices that would show Listen but have no on-device voice for the
        // language, once per language per ViewModel, and only after an answer exists (the
        // moment the button would have appeared) — mirrors the web.
        viewModelScope.launch {
            _uiState
                .map { state ->
                    TtsGate(
                        enabled = state.ttsServerEnabled && state.showListenButton,
                        engineReady = state.ttsEngineReady,
                        language = speechLanguage(state.currentLocale),
                        hasAnswer = state.messages.any {
                            it.role == Message.Role.ASSISTANT && !it.isStreaming &&
                                !it.isError && it.content.isNotBlank()
                        },
                    )
                }
                .distinctUntilChanged()
                .collect { gate ->
                    if (gate.enabled && gate.engineReady && gate.hasAnswer &&
                        !speechEngine.hasLocalVoice(gate.language) &&
                        ttsUnavailableReported.add(gate.language)
                    ) {
                        reportTtsEvent(AnalyticsHelper.EVENT_TTS_UNAVAILABLE, gate.language)
                    }
                }
        }
        // Fetch available translations from the backend with retry.
        viewModelScope.launch { fetchTranslationsWithRetry() }
        // Fetch book name mappings from the backend with retry.
        viewModelScope.launch { fetchBookNamesWithRetry() }
        // Fetch server-published config (the effective chat message-length
        // limit and per-session message limit) from the backend with retry
        // (BITB-075, BITB-156).
        viewModelScope.launch { fetchConfigWithRetry() }
        // Mirror the connectivity state into uiState so the UI can react.
        viewModelScope.launch {
            networkMonitor.isOffline.collect { offline ->
                _uiState.update { it.copy(isOffline = offline) }
            }
        }
    }

    /**
     * Fetches the available translations from the backend with exponential backoff.
     * Attempts up to [maxAttempts] times, starting with a [initialDelayMs] ms delay that
     * doubles on each retry. Falls back to an empty list when all attempts fail.
     */
    private suspend fun fetchTranslationsWithRetry(
        maxAttempts: Int = 3,
        initialDelayMs: Long = 1_000L,
    ) {
        var delayMs = initialDelayMs
        repeat(maxAttempts) { attempt ->
            try {
                val response = bibleApiService.getTranslations()
                _availableTranslations.value = response.translations
                translationPreferences.migrateLegacyPreference(response.translations)
                return
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                val isLastAttempt = attempt == maxAttempts - 1
                if (isLastAttempt) {
                    Timber.w(e, "Failed to fetch translations after $maxAttempts attempts; defaulting to empty list")
                    _availableTranslations.value = emptyList()
                } else {
                    Timber.w(e, "Failed to fetch translations (attempt ${attempt + 1}/$maxAttempts); retrying in ${delayMs}ms")
                    delay(delayMs)
                    delayMs *= 2
                }
            }
        }
    }

    /** Triggers a fresh fetch of available translations (e.g. after a network error banner). */
    fun refreshTranslations() {
        viewModelScope.launch { fetchTranslationsWithRetry() }
    }

    /**
     * Fetches book name mappings from the backend with exponential backoff.
     * Attempts up to [maxAttempts] times, starting with a [initialDelayMs] ms delay that
     * doubles on each retry. Falls back to null (no dynamic regex) when all attempts fail.
     */
    private suspend fun fetchBookNamesWithRetry(
        maxAttempts: Int = 3,
        initialDelayMs: Long = 1_000L,
    ) {
        var delayMs = initialDelayMs
        repeat(maxAttempts) { attempt ->
            try {
                val response = bibleApiService.getBookNames()
                _bookNames.value = response
                return
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                val isLastAttempt = attempt == maxAttempts - 1
                if (isLastAttempt) {
                    Timber.w(e, "Failed to fetch book names after $maxAttempts attempts; falling back to default regex")
                } else {
                    Timber.w(e, "Failed to fetch book names (attempt ${attempt + 1}/$maxAttempts); retrying in ${delayMs}ms")
                    delay(delayMs)
                    delayMs *= 2
                }
            }
        }
    }

    /**
     * BITB-471: drops a stale count and brings the counter and limit flag in line with the stored
     * count. Called on resume and, while the limit screen is up, once a minute.
     */
    fun refreshSessionState() {
        viewModelScope.launch { syncSessionState() }
    }

    /**
     * Holds [sessionMutex] so it cannot interleave with a count being written or a session being
     * reset, which would put an old count back on screen.
     */
    private suspend fun syncSessionState() {
        sessionMutex.withLock {
            sessionPreferences.expireStaleSession()
            val count = sessionPreferences.getInteractionCount()
            _uiState.update {
                it.copy(
                    interactionCount = count,
                    isSessionLimitReached = count >= it.sessionMaxRequests,
                )
            }
        }
    }

    /** The server said the session is used up (HTTP 429): the count is at the limit. */
    private suspend fun persistServerSessionLimit() {
        sessionMutex.withLock {
            val max = _uiState.value.sessionMaxRequests
            sessionPreferences.setInteractionCount(max)
            _uiState.update { it.copy(isSessionLimitReached = true, interactionCount = max) }
        }
    }

    /** Resets the persisted session and re-applies the zeroed state once no sync can be behind. */
    private suspend fun resetSession() {
        sessionMutex.withLock {
            sessionPreferences.resetSessionId()
            _uiState.update { it.copy(isSessionLimitReached = false, interactionCount = 0) }
        }
    }

    /**
     * Fetches server-published config from the backend with exponential backoff
     * (BITB-075, BITB-156). Attempts up to [maxAttempts] times, starting with a
     * [initialDelayMs] ms delay that doubles on each retry. Falls back to
     * leaving [ChatUiState.maxMessageLength] and [ChatUiState.sessionMaxRequests]
     * at their compiled-in defaults when all attempts fail, or when the response
     * doesn't include a valid positive value for a given field.
     */
    private suspend fun fetchConfigWithRetry(
        maxAttempts: Int = 3,
        initialDelayMs: Long = 1_000L,
    ) {
        var delayMs = initialDelayMs
        repeat(maxAttempts) { attempt ->
            try {
                val response = bibleApiService.getConfig()
                val maxLength = response.chat?.maxMessageLength
                if (maxLength != null && maxLength > 0) {
                    _uiState.update { it.copy(maxMessageLength = maxLength) }
                }
                val sessionMax = response.chat?.sessionMaxRequests
                if (sessionMax != null && sessionMax > 0) {
                    _uiState.update { it.copy(sessionMaxRequests = sessionMax) }
                    // BITB-471: a different limit can change whether it is reached.
                    syncSessionState()
                }
                // BITB-119: fail open — only an explicit `false` hides the Listen button.
                if (response.features?.ttsEnabled == false) {
                    _uiState.update { it.copy(ttsServerEnabled = false) }
                    speechEngine.stop()
                }
                return
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                val isLastAttempt = attempt == maxAttempts - 1
                if (isLastAttempt) {
                    Timber.w(e, "Failed to fetch config after $maxAttempts attempts; keeping fallback maxMessageLength/sessionMaxRequests")
                } else {
                    Timber.w(e, "Failed to fetch config (attempt ${attempt + 1}/$maxAttempts); retrying in ${delayMs}ms")
                    delay(delayMs)
                    delayMs *= 2
                }
            }
        }
    }

    // ── Read aloud (BITB-119) ────────────────────────────────────────────────

    /** Inputs that decide whether `tts_unavailable` should be reported. */
    private data class TtsGate(
        val enabled: Boolean,
        val engineReady: Boolean,
        val language: String,
        val hasAnswer: Boolean,
    )

    /** Primary language code that speech and telemetry use for [currentLocale] (e.g. "zh"). */
    private fun speechLanguage(currentLocale: String): String =
        Locale.forLanguageTag(currentLocale.ifBlank { Locale.getDefault().toLanguageTag() })
            .language

    /**
     * True when the Listen button may be shown for the current UI language: the server flag
     * is not explicitly off, the user preference is on, and an offline voice is installed.
     */
    fun canSpeak(): Boolean {
        val state = _uiState.value
        return state.ttsServerEnabled && state.showListenButton && state.ttsEngineReady &&
            speechEngine.hasLocalVoice(speechLanguage(state.currentLocale))
    }

    /**
     * Listen / Pause / Resume for one message (BITB-205): pauses it if it is the one speaking,
     * resumes it if it is the one paused, otherwise speaks its normalized text from the start
     * (replacing anything else that was speaking or paused).
     */
    fun toggleSpeak(
        message: Message,
        verseRefRegex: Regex,
        localizedToEnglish: Map<String, String>,
    ) {
        // Decide from the engine, not uiState: uiState mirrors it asynchronously, so a quick
        // second tap would otherwise see stale state and restart instead of pausing.
        if (speechEngine.speakingId.value == message.id) {
            speechEngine.pause()
            return
        }
        if (speechEngine.pausedId.value == message.id) {
            // Resume does not re-send tts_started. If it can't resume (focus denied) the
            // answer simply stays paused.
            speechEngine.resume()
            return
        }
        val language = speechLanguage(_uiState.value.currentLocale)
        val chunks = speakableChunks(message.content, language, verseRefRegex, localizedToEnglish)
        if (chunks.isEmpty()) return
        // BITB-247: every tap that reaches the engine is an attempt, so a refused speak() (no
        // voice / focus denied) counts as started and then start_failed; the failure rate
        // (start_failed + error) / started stays a true share of attempts.
        reportTtsEvent(AnalyticsHelper.EVENT_TTS_STARTED, language)
        if (!speechEngine.speak(message.id, chunks, language)) {
            reportTtsEvent(AnalyticsHelper.EVENT_TTS_START_FAILED, language)
        }
    }

    /**
     * Records one read-aloud event in Firebase and, fire-and-forget, in the backend sink
     * (BITB-247). Only the event name, language and fixed platform enums leave the device; a
     * failed POST is swallowed and never touches speech.
     */
    private fun reportTtsEvent(event: String, language: String) {
        analyticsHelper.logEvent(event, mapOf(AnalyticsHelper.PARAM_LOCALE to language))
        viewModelScope.launch(telemetryDispatcher) {
            try {
                bibleApiService.postClientEvent(ClientEventRequestDto(event = event, locale = language))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // telemetry must never fail speech
                Timber.v(e, "tts telemetry POST failed (ignored)")
            }
        }
    }

    /** Stops any answer being read aloud (conversation switch, background, settings off). */
    fun stopSpeaking() {
        speechEngine.stop()
    }

    /** Pauses the answer being read, keeping its position (app backgrounded; BITB-205). */
    fun pauseSpeaking() {
        speechEngine.pause()
    }

    /** Persists the "Show Listen button" preference. */
    fun setShowListenButton(show: Boolean) {
        _uiState.update { it.copy(showListenButton = show) }
        viewModelScope.launch { ttsPreferences.setShowListenButton(show) }
    }

    override fun onCleared() {
        speechEngine.stop()
        super.onCleared()
    }

    fun sendMessage(text: String) {
        val trimmed = text.trim()
        if (trimmed.isBlank() || _uiState.value.isLoading) return

        val userMessage = Message(
            id = UUID.randomUUID().toString(),
            role = Message.Role.USER,
            content = trimmed,
        )
        val assistantId = UUID.randomUUID().toString()
        val assistantPlaceholder = Message(
            id = assistantId,
            role = Message.Role.ASSISTANT,
            content = "",
            isStreaming = true,
        )

        _uiState.update {
            it.copy(
                messages = it.messages + userMessage + assistantPlaceholder,
                isLoading = true,
                error = null,
                languageSuggestion = null,
                followUps = emptyList(),
            )
        }

        streamJob = viewModelScope.launch {
            // Ensure a conversation row exists before persisting messages.
            val conversationId = ensureConversation(trimmed)

            // Persist the user message immediately.
            repository.saveMessage(conversationId, userMessage)

            val history = _uiState.value.messages
                .filter { !it.isStreaming }
                .dropLast(1) // exclude placeholder
                .takeLast(20) // cap history

            val translation = preferredTranslation.value.ifBlank { null }
            // BITB-471: a session idle for an hour starts afresh before this message counts.
            syncSessionState()
            val sessionId = sessionPreferences.getOrCreateSessionId()

            // BITB-255: pick local crisis contacts by country. An explicit pick in the crisis
            // card wins (region_override); otherwise the device locale's country.
            val regionOverride = sessionPreferences.getCrisisRegionOverride()?.takeIf { it.isNotBlank() }
            val region = regionOverride ?: Locale.getDefault().country.takeIf { it.length == 2 }

            val request = ChatRequest(
                message = trimmed,
                conversationHistory = history,
                preferredTranslation = translation,
                sessionId = sessionId,
                language = _uiState.value.currentLocale.ifBlank { null },
                region = region,
                regionOverride = regionOverride != null,
            )

            // Show warm-up hint if the backend hasn't responded within 3 seconds.
            val warmUpJob = launch {
                delay(3_000L)
                if (_uiState.value.isLoading) {
                    _uiState.update { it.copy(isBackendWarming = true) }
                }
            }

            var accumulatedContent = ""
            var finalVerses: List<Verse> = emptyList()
            var finalVersesCited: List<String> = emptyList()
            var finalFollowUps: List<String> = emptyList()
            var finalResolvedVerses: List<Verse> = emptyList()
            var didError = false
            var metadataMessageId = ""
            var metadataModel: String? = null // BITB-398
            val requestStartedAtMs = System.currentTimeMillis() // BITB-398
            // BITB-320: a stream that ends without `completion` is recovered via chat/finalize.
            // `receivedCompletion` also covers a terminal `done` chunk (legacy servers).
            var receivedCompletion = false
            var sawErrorEvent = false
            var recoveryReason: String? = null
            // BITB-255: crisis card from the first stream event; attached to the saved message.
            var crisisResources: CrisisResources? = null

            // Merges a completion (from the SSE `completion` event OR from chat/finalize) into the
            // in-flight turn. Both sources go through here so recovery behaves exactly as if
            // `completion` had arrived (BITB-320).
            fun applyCompletion(
                versesCited: List<String>,
                resolvedVerses: List<Verse>,
                correctedMessage: String?,
                followUps: List<String>,
            ) {
                if (versesCited.isNotEmpty()) {
                    finalVersesCited = versesCited
                }
                // Backend-resolved cited verses (with text). Merging these
                // into the verse pool ensures the "Cited" tab surfaces
                // citations that fell outside the semantic search — common
                // on follow-up questions whose pool reflects the short
                // follow-up text, not what the answer actually cited.
                if (resolvedVerses.isNotEmpty()) {
                    finalResolvedVerses = resolvedVerses
                }
                // Grounding rewrote a fabricated/mismatched verse quote: the
                // streamed text is already on screen, so replace it with the
                // authoritative corrected body.
                correctedMessage?.let { corrected ->
                    accumulatedContent = corrected
                    _uiState.update { state ->
                        state.copy(
                            messages = state.messages.map { msg ->
                                if (msg.id == assistantId) {
                                    msg.copy(content = accumulatedContent)
                                } else msg
                            },
                        )
                    }
                }
                // Suggested follow-up questions (BITB-149). Only set when
                // non-empty; already cleared at turn-start above, so an
                // absent/suppressed field must not clear it back to empty here.
                // Gated by the rollout flag (BITB-080): when the
                // flag is off Android ignores the field entirely — no chips,
                // no crash, no empty row (the existing degrade-silently contract).
                // BITB-254: keep them on the assistant message regardless of the
                // flag -- they are echoed back in conversation_history so the
                // model keeps writing the trailer, even when chips are hidden.
                if (followUps.isNotEmpty()) {
                    finalFollowUps = followUps
                }
                if (followUpsEnabled && followUps.isNotEmpty()) {
                    _uiState.update { state -> state.copy(followUps = followUps) }
                }
            }

            repository
                .chatStream(request)
                .catch { e ->
                    // BITB-320: a network error / timeout AFTER content keeps the text and goes
                    // to recovery (finalize) instead of replacing it with an error message. A
                    // user Stop (job no longer active) never recovers. With no content, or for a
                    // non-IO failure (HTTP status etc.), fall through to the old error path.
                    if (isActive && e is IOException && accumulatedContent.isNotBlank()) {
                        Timber.w(e, "chatStream interrupted after content; will finalize")
                        recoveryReason =
                            if (e is InterruptedIOException) "timeout" else "network_error"
                        return@catch
                    }
                    Timber.e(e, "chatStream error")
                    didError = true
                    warmUpJob.cancel()
                    val errorMessage = mapExceptionToMessage(e)
                    _uiState.update { state ->
                        // When the session limit is reached, deliver the invitation text as a
                        // proper assistant message (matching web-frontend behaviour) rather than
                        // flagging it as an error.  isSessionLimitReached was already set to
                        // true inside mapExceptionToMessage before this update runs.
                        val isSessionLimit = state.isSessionLimitReached
                        state.copy(
                            messages = state.messages.map { msg ->
                                if (msg.id == assistantId) {
                                    if (isSessionLimit) {
                                        msg.copy(
                                            content = errorMessage,
                                            isStreaming = false,
                                            isError = false,
                                        )
                                    } else {
                                        // Carry the (often empathetic) explanation on the
                                        // message itself so it renders in the chat bubble
                                        // above the Retry button. Previously this was left
                                        // empty and the text only went to the snackbar, which
                                        // ChatScreen suppresses whenever an inline Retry exists
                                        // — so blocked/error messages showed only a bare Retry
                                        // button with no explanation.
                                        msg.copy(
                                            content = errorMessage,
                                            isStreaming = false,
                                            isError = true,
                                        )
                                    }
                                } else msg
                            },
                            isLoading = false,
                            isBackendWarming = false,
                            error = if (isSessionLimit) null else errorMessage,
                        )
                    }
                }
                .onCompletion { cause ->
                    // Turnstile token consumption is now centralised in
                    // TurnstileInterceptor — every gated POST clears the cached
                    // token and triggers a WebView reset, so each repository
                    // (chat, church, feedback) inherits the fix without having
                    // to remember to call onTokenConsumed() here.
                    warmUpJob.cancel()

                    if (!didError) {
                        // BITB-320: the stream ended without `completion` but text arrived (EOF,
                        // `error` event, network error / timeout after content). Keep the text
                        // and ask the server for the chips + verses. `cause == null && isActive`
                        // excludes a user Stop (which cancels the job). One attempt plus one
                        // silent retry; no snackbar or error state either way.
                        var interrupted = false
                        if (!receivedCompletion && cause == null && isActive &&
                            accumulatedContent.isNotBlank()
                        ) {
                            val reason = recoveryReason ?: if (sawErrorEvent) "error_event" else "eof"
                            val recovered: FinalizeResult? = try {
                                if (accumulatedContent.length > MAX_FINALIZE_ASSISTANT_CHARS) {
                                    // The server would reject the text (422): go straight to the
                                    // local fallback (strip trailer, mark interrupted).
                                    null
                                } else recoverCompletion(
                                    FinalizeRequest(
                                        message = trimmed,
                                        assistantText = accumulatedContent,
                                        conversationHistory = history,
                                        preferredTranslation = translation,
                                        language = request.language,
                                        sessionId = sessionId,
                                        messageId = metadataMessageId.ifBlank { null },
                                        reason = reason,
                                    ),
                                )
                            } catch (e: CancellationException) {
                                // The user pressed Stop while recovery ran: keep the partial text.
                                null
                            }
                            if (recovered != null) {
                                applyCompletion(
                                    recovered.versesCited,
                                    recovered.resolvedVerses,
                                    recovered.correctedMessage,
                                    recovered.followUps,
                                )
                                interrupted = recovered.truncated
                            } else {
                                // Finalize failed (or Stop): never show a leaked trailer.
                                accumulatedContent = stripAnswerTrailer(accumulatedContent)
                                interrupted = isActive
                            }
                        }

                        // Merge backend-resolved cited verses into the message's verse
                        // list (deduped by reference). This both feeds the verse panel
                        // and persists them in versesJson, so the "Cited" tab survives
                        // a reload even for verses outside the semantic pool.
                        val mergedVerses = if (finalResolvedVerses.isEmpty()) {
                            finalVerses
                        } else {
                            val existing = finalVerses
                                .map { "${it.book}${it.chapter}:${it.verse}" }
                                .toHashSet()
                            finalVerses + finalResolvedVerses.filterNot { v ->
                                "${v.book}${v.chapter}:${v.verse}" in existing
                            }
                        }
                        val finalAssistant = Message(
                            id = assistantId,
                            role = Message.Role.ASSISTANT,
                            content = accumulatedContent,
                            verses = mergedVerses,
                            isStreaming = false,
                            messageId = metadataMessageId,
                            versesCited = finalVersesCited,
                            crisisResources = crisisResources,
                            followUps = finalFollowUps,
                            isInterrupted = interrupted,
                            model = metadataModel,
                            responseTimeMs = (System.currentTimeMillis() - requestStartedAtMs)
                                .coerceIn(0L, Int.MAX_VALUE.toLong()).toInt(),
                            sessionId = sessionId,
                        )
                        // Use NonCancellable so that DB writes and the isLoading reset always
                        // complete even when the coroutine was cancelled by the Stop button.
                        // Without this, the first suspending call (saveMessage) throws
                        // CancellationException and isLoading stays true permanently.
                        withContext(NonCancellable) {
                            // Persist finished assistant message and bump conversation timestamp.
                            repository.saveMessage(conversationId, finalAssistant)
                            repository.touchConversation(conversationId)

                            sessionMutex.withLock {
                                _uiState.update { state ->
                                    val newCount = state.interactionCount + 1
                                    // Detect the exact moment the session limit is reached so we can
                                    // proactively block the input and show the invitation message —
                                    // no need for the user to attempt a failing extra request.
                                    val sessionLimitJustReached =
                                        !state.isSessionLimitReached && newCount >= state.sessionMaxRequests
                                    // Append new verses, deduplicating by reference only (not translation)
                                    // so each verse appears once regardless of which translation it came from.
                                    val existingRefs = state.allVerses.map { "${it.book}${it.chapter}:${it.verse}" }.toHashSet()
                                    val dedupedNew = mergedVerses.filterNot { v ->
                                        "${v.book}${v.chapter}:${v.verse}" in existingRefs
                                    }
                                    // When the limit is just reached, append a synthetic assistant
                                    // message so the user sees the invitation in the conversation.
                                    val limitMessage = if (sessionLimitJustReached) {
                                        Message(
                                            id = UUID.randomUUID().toString(),
                                            role = Message.Role.ASSISTANT,
                                            content = context.getString(R.string.error_session_limit, state.sessionMaxRequests),
                                        )
                                    } else null
                                    state.copy(
                                        messages = state.messages.map { msg ->
                                            if (msg.id == assistantId) finalAssistant else msg
                                        } + listOfNotNull(limitMessage),
                                        isLoading = false,
                                        isBackendWarming = false,
                                        interactionCount = newCount,
                                        isSessionLimitReached = state.isSessionLimitReached || sessionLimitJustReached,
                                        // Show the banner exactly once, at interaction 3.
                                        // Using == rather than >= prevents re-showing the banner
                                        // after it has been dismissed (banner=false, inline=false).
                                        showChurchFinderBanner = !state.showChurchFinderBanner &&
                                            !state.showChurchFinderInlineCard &&
                                            newCount == 3,
                                        // Show the inline card after 5 interactions if the banner
                                        // was already dismissed without opening the sheet.
                                        showChurchFinderInlineCard = state.showChurchFinderInlineCard ||
                                            (newCount >= 5 && !state.showChurchFinderBanner),
                                        allVerses = state.allVerses + dedupedNew,
                                    )
                                }
                                // Persist the new count so the per-session message limit
                                // survives app restarts and conversation loads. state is
                                // the in-memory mirror of the persisted value; write it back.
                                sessionPreferences.setInteractionCount(_uiState.value.interactionCount)
                            }
                        }
                    }
                }
                .collect { chunk ->
                    // First content chunk received — cancel the warm-up hint.
                    if (accumulatedContent.isEmpty() && chunk.content.isNotEmpty()) {
                        warmUpJob.cancel()
                        _uiState.update { it.copy(isBackendWarming = false) }
                    }

                    // BITB-255: the crisis card is the FIRST event of a crisis turn, before metadata.
                    // Attach it to the in-flight assistant message straight away. The card lives on
                    // the message itself, so it survives a stop or a later stream error.
                    if (chunk.type == "crisis_resources") {
                        // BITB-433: a null payload still shows the card (heading + 112 hint).
                        (chunk.crisisResources ?: CrisisResources(kind = "self_harm")).let { card ->
                            crisisResources = card
                            _uiState.update { state ->
                                state.copy(
                                    messages = state.messages.map { msg ->
                                        if (msg.id == assistantId) msg.copy(crisisResources = card) else msg
                                    },
                                )
                            }
                        }
                        return@collect
                    }

                    // Handle metadata events (sent before content chunks).
                    if (chunk.type == "metadata") {
                        metadataMessageId = chunk.messageId
                        metadataModel = chunk.model.ifBlank { null }
                        // Verses are delivered in the metadata event via scripture_context.
                        if (chunk.verses.isNotEmpty()) finalVerses = chunk.verses
                        // Update the in-progress assistant message with the backend message_id.
                        _uiState.update { state ->
                            state.copy(
                                messages = state.messages.map { msg ->
                                    if (msg.id == assistantId) {
                                        msg.copy(messageId = chunk.messageId)
                                    } else msg
                                },
                                detectedTranslation = chunk.detectedTranslation.ifBlank { state.detectedTranslation },
                                // Show the language-switch banner only when the backend is
                                // confident the message was typed in a different language than
                                // the user's explicitly-selected UI locale.
                                languageSuggestion = chunk.languageSuggestion?.takeIf {
                                    it.isNotBlank() && it != state.currentLocale
                                },
                            )
                        }
                        return@collect
                    }

                    // BITB-320: an `error` event (the server failed mid-reply). Remember it so the
                    // end of the stream is recovered via finalize with reason "error_event".
                    if (chunk.type == "error") {
                        sawErrorEvent = true
                        return@collect
                    }

                    // Handle completion event with server-extracted verse citations.
                    if (chunk.type == "completion") {
                        receivedCompletion = true
                        applyCompletion(
                            chunk.versesCited,
                            chunk.resolvedVerses,
                            chunk.correctedMessage,
                            chunk.followUps,
                        )
                        return@collect
                    }

                    if (chunk.done) receivedCompletion = true
                    accumulatedContent += chunk.content
                    if (chunk.done) finalVerses = chunk.verses

                    // Update the streaming message in-place on every chunk.
                    _uiState.update { state ->
                        state.copy(
                            messages = state.messages.map { msg ->
                                if (msg.id == assistantId) {
                                    msg.copy(content = accumulatedContent)
                                } else msg
                            },
                        )
                    }
                }
        }
    }

    /**
     * BITB-320: calls chat/finalize once and, on failure, once more after a short silent delay.
     * Returns null when both attempts fail. [CancellationException] (user Stop) propagates.
     */
    private suspend fun recoverCompletion(request: FinalizeRequest): FinalizeResult? {
        repeat(FINALIZE_ATTEMPTS) { attempt ->
            try {
                return repository.finalizeMessage(request)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Timber.w(e, "chat finalize attempt %d failed", attempt + 1)
            }
            if (attempt < FINALIZE_ATTEMPTS - 1) delay(FINALIZE_RETRY_DELAY_MS)
        }
        return null
    }

    /**
     * Cancels the in-flight streaming response, if any. The partial assistant
     * message accumulated so far is kept and persisted via the onCompletion
     * handler in [sendMessage], so the user sees what was produced before they
     * stopped generation.
     */
    fun cancelStream() {
        streamJob?.takeIf { it.isActive }?.cancel()
    }

    /**
     * Returns the current conversation ID, creating a new conversation in Room
     * if one doesn't exist yet. Should be called on the first message of a session.
     */
    private suspend fun ensureConversation(firstMessageText: String): String {
        val existing = _uiState.value.currentConversationId
        if (existing != null) return existing

        val newId = UUID.randomUUID().toString()
        val conversation = repository.createConversation(id = newId, title = firstMessageText)
        _uiState.update { it.copy(currentConversationId = conversation.id) }
        lastConversationPreferences.setLastConversationId(conversation.id)
        return conversation.id
    }

    /** Load a previously saved conversation by ID and replace in-memory messages. */
     fun loadConversation(conversationId: String) {
        speechEngine.stop() // BITB-119: never keep reading the previous thread
        // Clear stale chips from whatever thread was previously active exactly once,
        // synchronously, when switching conversations. This must NOT happen inside the
        // collector below: observeMessages is a live Room Flow that re-emits every time
        // a message is saved — including the assistant's own message at the end of a
        // turn that just set followUps from the completion event — and clearing it there
        // would wipe the chips within the same turn, every time (BITB-149 regression).
        _uiState.update { it.copy(followUps = emptyList()) }
        viewModelScope.launch {
            lastConversationPreferences.setLastConversationId(conversationId)
            repository.observeMessages(conversationId).collect { messages ->
                // Re-derive allVerses from loaded messages (deduplicated).
                val allVerses = messages
                    .filter { it.role == Message.Role.ASSISTANT }
                    .flatMap { it.verses }
                    .distinctBy { "${it.book}${it.chapter}:${it.verse}" }
                // Intentionally do NOT recompute interactionCount / isSessionLimitReached
                // from these messages. The limit is per session_id (shared across all
                // conversations and matching the backend), not per conversation thread —
                // an old thread's historical messages belong to past sessions. The current
                // session count is restored from DataStore on init and must be preserved
                // here. Deriving it from the loaded thread would reintroduce
                // per-conversation behaviour and diverge from the backend's 429.
                _uiState.update { it.copy(messages = messages, currentConversationId = conversationId, allVerses = allVerses) }
            }
        }
    }

    /**
     * Resolve the conversation to land on at app launch.
     *
     * Returns the id of the last conversation the user opened if it still exists,
     * or `null` if there is no prior conversation. The caller decides whether to
     * navigate to `chat/<id>` or `chat/new`.
     */
    suspend fun resolveResumeConversationId(): String? {
        val candidate = lastConversationPreferences.getLastConversationId() ?: return null
        val exists = repository.observeConversations().first().any { it.id == candidate }
        if (!exists) {
            lastConversationPreferences.setLastConversationId(null)
            return null
        }
        return candidate
    }

    /** Reset in-memory state and clear the active conversation ID (starts a new session). */
    fun startNewConversation() {
        speechEngine.stop() // BITB-119
        viewModelScope.launch {
            // NonCancellable: setLocale() calls this right before the Activity recreate and
            // the nav pop (BITB-331), which can clear this ViewModel mid-write.
            withContext(NonCancellable) { resetSession() }
        }
        _uiState.update {
            it.copy(
                messages = emptyList(),
                error = null,
                isLoading = false,
                isBackendWarming = false,
                currentConversationId = null,
                isSessionLimitReached = false,
                interactionCount = 0,
                showChurchFinderBanner = false,
                showChurchFinderInlineCard = false,
                allVerses = emptyList(),
                languageSuggestion = null,
                followUps = emptyList(),
            )
        }
        _churchFinderSheetState.value = ChurchFinderSheetState.Idle
    }

    /**
     * Non-destructive default for a session-limit hit (BITB-156, mirrors web
     * handleContinueConversation in ChatIsland.tsx). Rotates only the
     * session/rate-limit key — a fresh session_id gives a fresh server-side
     * quota — so the visible thread survives: messages, currentConversationId,
     * verses and every other piece of conversation state are left untouched.
     * Contrast with [startNewConversation], which also clears the thread.
     */
    fun continueConversation() {
        viewModelScope.launch {
            // Atomically issues a new session_id and zeroes the persisted
            // interaction count (same call startNewConversation uses).
            resetSession()
        }
        _uiState.update {
            it.copy(
                isSessionLimitReached = false,
                interactionCount = 0,
            )
        }
    }

    /**
     * BITB-255: stores the country the user picked in the crisis card's "Not in X?" picker.
     * Used (with `region_override = true`) from the next message on; stays on this device.
     */
    fun setCrisisRegionOverride(code: String) {
        viewModelScope.launch { sessionPreferences.setCrisisRegionOverride(code) }
    }

    /**
     * BITB-255: the user picked [code] in the crisis card of message [messageLocalId].
     * Saves the override for future requests, then fetches that country's numbers and swaps
     * them into the card already on screen (and into the saved message, so history keeps the
     * new card). On any failure the old card stays and the card's own "from your next
     * message" note applies. A card still streaming is left alone: its final save would
     * overwrite the swap, so only the override is stored.
     */
    fun onCrisisCountrySelected(messageLocalId: String, code: String) {
        setCrisisRegionOverride(code)
        val target = _uiState.value.messages.firstOrNull { it.id == messageLocalId }
        val current = target?.crisisResources ?: return
        if (target.isStreaming) return
        viewModelScope.launch {
            val language = _uiState.value.currentLocale.ifBlank { Locale.getDefault().toLanguageTag() }
            val fresh = try {
                bibleApiService.getCrisisResources(
                    CrisisResourcesRequestDto(country = code, language = language, kind = current.kind),
                ).toDomain()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Timber.w(e, "Crisis card refresh failed; keeping the existing card")
                return@launch
            }
            _uiState.update { state ->
                state.copy(
                    messages = state.messages.map { msg ->
                        if (msg.id == messageLocalId) msg.copy(crisisResources = fresh) else msg
                    },
                )
            }
            val conversationId = _uiState.value.currentConversationId ?: return@launch
            _uiState.value.messages.firstOrNull { it.id == messageLocalId }?.let { updated ->
                if (!updated.isStreaming) repository.saveMessage(conversationId, updated)
            }
        }
    }

    /**
     * Re-sends the last user message, discarding the empty/error assistant placeholder.
     * No-op if there is no prior user message or if the app is currently loading.
     */
    fun retryLastMessage() {
        if (_uiState.value.isLoading) return

        val messages = _uiState.value.messages
        val lastUserMessage = messages.lastOrNull { it.role == Message.Role.USER } ?: return

        // Remove the trailing assistant placeholder (error or blank) if present
        val trimmedMessages = messages.dropLastWhile { it.role == Message.Role.ASSISTANT }

        _uiState.update { it.copy(messages = trimmedMessages, error = null) }
        sendMessage(lastUserMessage.content)
    }

    /**
     * Updates the language locale in-memory, persists it via DataStore, and applies
     * it system-wide so every stringResource() reflects the new locale after the
     * Activity recreate that AppCompatDelegate.setApplicationLocales triggers.
     *
     * Persistence must complete before localeApplier.apply() triggers recreation.
     * If apply() fires first, the init-block languageFlow collector sees the old
     * DataStore value and overwrites _uiState back to the previous locale for the
     * duration of the recreation window, causing a visible revert to the old language.
     *
     * BITB-331: a real language change also starts a new conversation (the old one stays in
     * history), so the previous language's thread is not shown after the switch. Callers
     * navigate to `chat/new` when this returns true; the NavHost survives Activity recreation,
     * so the destination must be made explicit.
     *
     * @return true when the locale actually changed (and a new conversation was started).
     */
    fun setLocale(locale: String): Boolean {
        if (locale == _uiState.value.currentLocale) return false
        Timber.tag("VoxLocale").i("ChatViewModel.setLocale(%s) called", locale)
        speechEngine.stop() // BITB-119: the answer language no longer matches the UI language
        startNewConversation() // BITB-331: reset thread + rotate session before the recreate
        _uiState.update { it.copy(currentLocale = locale) }
        // NonCancellable (BITB-331): navigating to chat/new pops this screen's back-stack entry,
        // which may clear this ViewModel; the persist + apply must still finish. There is no
        // application-scoped CoroutineScope in the repo yet (see BITB-337).
        viewModelScope.launch {
            withContext(NonCancellable) {
                languagePreferences.setLanguage(locale)
                localeApplier.apply(locale)
            }
        }
        return true
    }

    /**
     * Updates the theme mode in-memory and persists it via DataStore.
     *
     * @param mode One of "light", "dark", or "system".
     */
    fun setThemeMode(mode: String) {
        _uiState.update { it.copy(themeMode = mode) }
        viewModelScope.launch {
            themePreferences.setThemeMode(mode)
        }
    }

    /**
     * Persists the user's preferred Bible translation ID via DataStore.
     *
     * @param id Translation ID (e.g. "KJV"), or "" to clear the preference.
     */
    fun setPreferredTranslation(id: String) {
        viewModelScope.launch {
            translationPreferences.setPreferredTranslation(_uiState.value.currentLocale, id)
        }
    }

    fun clearError() {
        _uiState.update { it.copy(error = null) }
    }

    /** BITB-252: clears the one-shot "speech engine didn't respond" notice once shown. */
    fun clearSpeechNotice() {
        _uiState.update { it.copy(speechNotice = null) }
    }

    /** Clears the session-limit flag without starting a new conversation. */
    fun dismissSessionLimit() {
        _uiState.update { it.copy(isSessionLimitReached = false) }
    }

    /**
     * Submits thumbs-up or thumbs-down feedback for an assistant message.
     *
     * @param messageLocalId The local UUID of the assistant [Message] (its [Message.id]).
     * @param rating "positive" or "negative".
     * @param comment Optional free-text comment the user added on thumbs-down.
     */
    fun submitFeedback(messageLocalId: String, rating: String, comment: String? = null, reason: String? = null) {
        // Look up the message and its context (user message preceding it).
        val messages = _uiState.value.messages
        val assistantMsg = messages.firstOrNull { it.id == messageLocalId } ?: return
        if (assistantMsg.messageId.isBlank()) return // no backend message_id yet — skip

        // Find the user message that immediately preceded this assistant message.
        val assistantIndex = messages.indexOf(assistantMsg)
        val userMessage = messages.subList(0, assistantIndex).lastOrNull { it.role == Message.Role.USER }

        _uiState.update { it.copy(isFeedbackSubmitting = true) }

        viewModelScope.launch {
            try {
                val feedbackRating = if (rating == "positive") FeedbackRating.POSITIVE else FeedbackRating.NEGATIVE
                repository.submitFeedback(
                    messageId = assistantMsg.messageId,
                    rating = feedbackRating,
                    userMessage = userMessage?.content ?: "",
                    assistantResponse = assistantMsg.content,
                    comment = comment,
                    reason = if (feedbackRating == FeedbackRating.NEGATIVE) reason else null,
                    versesCited = assistantMsg.versesCited.takeIf { it.isNotEmpty() },
                    modelUsed = assistantMsg.model,
                    responseTimeMs = assistantMsg.responseTimeMs,
                    sessionId = assistantMsg.sessionId,
                )
                _uiState.update { state ->
                    state.copy(
                        feedbackGiven = state.feedbackGiven + (messageLocalId to rating),
                        isFeedbackSubmitting = false,
                    )
                }
                Timber.i("Feedback submitted: messageId=%s rating=%s", assistantMsg.messageId, rating)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                Timber.e(e, "Failed to submit feedback")
                _uiState.update { it.copy(isFeedbackSubmitting = false) }
            }
        }
    }

    /** Deletes the active conversation from DB and resets in-memory state. */
    fun clearConversation() {
        speechEngine.stop() // BITB-119
        // Stop any in-flight stream first: its onCompletion would otherwise try to persist
        // the assistant message against the conversation we are about to delete.
        cancelStream()
        val conversationId = _uiState.value.currentConversationId
        _uiState.update { it.copy(messages = emptyList(), error = null, isLoading = false, currentConversationId = null, allVerses = emptyList(), followUps = emptyList()) }
        if (conversationId != null) {
            viewModelScope.launch {
                lastConversationPreferences.setLastConversationId(null)
                repository.deleteConversation(conversationId)
            }
        }
    }

    /** Deletes ALL conversations from DB and resets in-memory state. */
    fun clearAllConversations() {
        speechEngine.stop() // BITB-119
        // Stop any in-flight stream first: its onCompletion would otherwise try to persist
        // the assistant message against a conversation we are about to delete.
        cancelStream()
        _uiState.update { it.copy(messages = emptyList(), error = null, isLoading = false, currentConversationId = null, allVerses = emptyList(), followUps = emptyList()) }
        viewModelScope.launch {
            lastConversationPreferences.setLastConversationId(null)
            repository.clearAllConversations()
        }
    }

    // ---------------------------------------------------------------------------
    // Chapter sheet
    // ---------------------------------------------------------------------------

    /**
     * Loads all verses for [book] and [chapter] from the API and updates [chapterSheetState].
     */
    fun loadChapter(book: String, chapter: Int, translation: String?) {
        loadChapterJob?.cancel()
        _chapterSheetState.value = ChapterSheetState.Loading
        loadChapterJob = viewModelScope.launch {
            try {
                // The reference book name comes from the LLM in the conversation language
                // (e.g. German "2 Korinther"); the backend chapter lookup is keyed by English
                // names. Normalize first so localized references resolve instead of 404ing.
                val normalizedBook = normalizeBookName(book, localizedToEnglish.value)
                // Pass the active UI language so that, with no explicit translation,
                // the backend defaults to the version for the language the user is
                // reading rather than English (OkHttp sends no Accept-Language). When
                // the user has no explicit preference, fall back to the default locale
                // config (the device language), then to English.
                val lang = _uiState.value.currentLocale.ifBlank {
                    Locale.getDefault().language.ifBlank { "en" }
                }
                val response = withTimeoutOrNull(CHAPTER_LOAD_TIMEOUT_MS) {
                    bibleApiService.getChapter(normalizedBook, chapter, translation, lang)
                }
                if (response == null) {
                    _chapterSheetState.value =
                        ChapterSheetState.Error(context.getString(R.string.error_timeout))
                } else {
                    _chapterSheetState.value = ChapterSheetState.Success(response)
                }
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                Timber.e(e, "loadChapter error: $book $chapter")
                _chapterSheetState.value = ChapterSheetState.Error(mapExceptionToMessage(e))
            }
        }
    }

    /** Resets the chapter sheet state back to [ChapterSheetState.Idle]. */
    fun clearChapterSheet() {
        _chapterSheetState.value = ChapterSheetState.Idle
    }

    // ---------------------------------------------------------------------------
    // Church Finder
    // ---------------------------------------------------------------------------

    /**
     * Dismisses the church-finder banner without opening the sheet.
     * Also hides the inline card if it was already shown.
     */
    fun dismissChurchFinderBanner() {
        _uiState.update {
            it.copy(
                showChurchFinderBanner = false,
                showChurchFinderInlineCard = false,
            )
        }
    }

    /** Dismisses the language-switch suggestion banner without switching locale. */
    fun dismissLanguageSuggestion() {
        _uiState.update { it.copy(languageSuggestion = null) }
    }

    /**
     * Called when the user taps "Find a Church" — dismisses the banner, shows
     * the inline card, and triggers the bottom sheet to open (caller observes
     * [churchFinderSheetState] transitioning away from Idle).
     *
     * The bottom sheet itself calls [searchChurches] with the user-supplied location.
     */
    fun openChurchFinder() {
        _uiState.update {
            it.copy(
                showChurchFinderBanner = false,
                showChurchFinderInlineCard = true,
            )
        }
        // Reset to Idle so ChatScreen knows to open the sheet.
        _churchFinderSheetState.value = ChurchFinderSheetState.Idle
    }

    /**
     * Searches for churches near [location] (English city name).
     * Updates [churchFinderSheetState] from Loading → Success / Error.
     */
    fun searchChurches(location: String) {
        if (location.isBlank()) return
        _churchFinderSheetState.value = ChurchFinderSheetState.Loading
        viewModelScope.launch {
            try {
                val churches = churchRepository.searchChurches(location.trim())
                _churchFinderSheetState.value = ChurchFinderSheetState.Success(
                    churches = churches,
                    location = location.trim(),
                )
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                // Bug reports send this log, so neither the typed place nor the exception text, which
                // can quote the response, may go into it (BITB-532).
                Timber.e("searchChurches error: %s", e.javaClass.simpleName)
                _churchFinderSheetState.value = ChurchFinderSheetState.Error(
                    mapExceptionToMessage(e),
                )
            }
        }
    }

    /** Resets the church-finder sheet state back to [ChurchFinderSheetState.Idle]. */
    fun clearChurchFinderSheet() {
        _churchFinderSheetState.value = ChurchFinderSheetState.Idle
    }

    // ---------------------------------------------------------------------------
    // Contact Form
    // ---------------------------------------------------------------------------

    /**
     * Submits the contact form to the backend.
     *
     * @param subject One of the [ContactSubject] constants.
     * @param message The user's free-text message (non-blank).
     * @param email   Optional reply-to email address.
     */
    fun submitContact(subject: String, message: String, email: String?) {
        if (message.isBlank()) return
        _contactFormState.value = ContactFormState.Submitting
        viewModelScope.launch {
            try {
                contactRepository.submitContact(
                    subject = subject,
                    message = message,
                    email = email,
                )
                _contactFormState.value = ContactFormState.Success
                Timber.i("Contact submitted: subject=%s", subject)
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                Timber.e(e, "Failed to submit contact form")
                _contactFormState.value = ContactFormState.Error(
                    mapContactExceptionToMessage(e),
                )
            }
        }
    }

    /** Resets the contact form state back to [ContactFormState.Idle]. */
    fun resetContactForm() {
        _contactFormState.value = ContactFormState.Idle
    }

    // ---------------------------------------------------------------------------
    // Diagnostic / bug report
    // ---------------------------------------------------------------------------

    /**
     * Sends a bug report through the app's built-in contact pipeline (same
     * backend path used by the contact form) with the user's answers, device
     * metadata, and current diagnostic log in the message body.
     *
     * Transitions [diagnosticReportState] through Submitting → Success or
     * Error so the bottom sheet can show a spinner, a success screen, or an
     * inline error message.
     */
    fun sendDiagnosticEmail(whatWereYouDoing: String, whatDidYouExpect: String, email: String? = null) {
        _diagnosticReportState.value = ContactFormState.Submitting
        viewModelScope.launch {
            try {
                val log = LogCollector.getLog()
                val body = buildBugReportBody(whatWereYouDoing, whatDidYouExpect, log)
                contactRepository.submitContact(
                    subject = ContactSubject.BUG,
                    message = body,
                    email = email,
                    userAgent = "Android/${android.os.Build.VERSION.RELEASE} " +
                        "(SDK ${android.os.Build.VERSION.SDK_INT}; " +
                        "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL})",
                )
                _diagnosticReportState.value = ContactFormState.Success
                Timber.i("Diagnostic bug report submitted")
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                Timber.e(e, "Failed to send diagnostic email")
                _diagnosticReportState.value = ContactFormState.Error(
                    mapContactExceptionToMessage(e),
                )
            }
        }
    }

    /** Resets the diagnostic-report state to [ContactFormState.Idle]. */
    fun resetDiagnosticReport() {
        _diagnosticReportState.value = ContactFormState.Idle
    }

    /**
     * Writes the diagnostic log to a cache file and opens the system share
     * sheet so the user can save or send it via any app of their choice.
     * This is the secondary "save locally" option in the bug-report flow.
     */
    fun saveDiagnosticLogLocally(context: Context) {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val uri = writeLogToCache(context) ?: return@launch
                val intent = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_STREAM, uri)
                    putExtra(Intent.EXTRA_SUBJECT, "Vox Quieta Debug Log")
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(
                    Intent.createChooser(intent, "Share debug log").apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    },
                )
            } catch (e: Exception) {
                if (e is CancellationException) throw e
                Timber.e(e, "Failed to share debug logs")
            }
        }
    }

    private fun writeLogToCache(context: Context): android.net.Uri? {
        return try {
            val log = LogCollector.getLog()
            val file = File(context.cacheDir, "bible_inspiration_debug.log")
            file.writeText(log)
            FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                file,
            )
        } catch (e: Exception) {
            Timber.e(e, "Failed to write debug log to cache")
            null
        }
    }

    private fun buildBugReportBody(
        whatWereYouDoing: String,
        whatDidYouExpect: String,
        diagnosticLog: String,
    ): String {
        val doing = whatWereYouDoing.trim().ifEmpty { "(not provided)" }
        val expected = whatDidYouExpect.trim().ifEmpty { "(not provided)" }
        val log = diagnosticLog.ifBlank { "(no log entries captured)" }
        val versionName = try {
            org.voxquieta.app.BuildConfig.VERSION_NAME
        } catch (_: Throwable) {
            "unknown"
        }
        return buildString {
            appendLine("What were you doing?")
            appendLine(doing)
            appendLine()
            appendLine("What did you expect to happen?")
            appendLine(expected)
            appendLine()
            appendLine("---")
            appendLine("App version: $versionName")
            appendLine("Android: ${android.os.Build.VERSION.RELEASE} (SDK ${android.os.Build.VERSION.SDK_INT})")
            appendLine("Device: ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}")
            appendLine()
            appendLine("Diagnostic log:")
            appendLine(log)
        }
    }


    // ---------------------------------------------------------------------------
    // Private helpers
    // ---------------------------------------------------------------------------

    /**
     * Error mapping for the contact pipeline (contact form + diagnostic report).
     *
     * Unlike the chat path — where a 422 realistically means an over-long message —
     * a 422 from `POST /api/v1/feedback/contact` is the required email field being
     * missing or malformed. Surface that instead of the misleading "message too
     * long" string; everything else falls back to the shared mapping.
     */
    private fun mapContactExceptionToMessage(e: Throwable): String = when {
        e is HttpException && e.code() == 422 ->
            context.getString(R.string.error_contact_email_invalid)
        else -> mapExceptionToMessage(e)
    }

    private fun mapExceptionToMessage(e: Throwable): String = when {
        e is UnknownHostException || e is ConnectException ->
            context.getString(R.string.error_network)
        e is SocketTimeoutException ->
            context.getString(R.string.error_timeout)
        e is HttpException && e.code() == 429 -> {
            val body = e.response()?.errorBody()?.string() ?: ""
            if (body.contains("session_lifetime_limit")) {
                _uiState.update { it.copy(isSessionLimitReached = true, isLoading = false) }
                // BITB-471: store the reached limit with a timestamp, so it expires too.
                viewModelScope.launch { persistServerSessionLimit() }
                context.getString(R.string.error_session_limit, _uiState.value.sessionMaxRequests)
            } else {
                context.getString(R.string.error_server)
            }
        }
        e is HttpException && e.code() == 400 -> {
            val body = e.response()?.errorBody()?.string() ?: ""
            if (body.contains("content_blocked")) {
                context.getString(R.string.error_content_blocked)
            } else {
                context.getString(R.string.error_server)
            }
        }
        // 403: Cloudflare Turnstile bot verification. The backend returns a
        // body with code TURNSTILE_REQUIRED (no/empty token reached the server)
        // or TURNSTILE_FAILED (token rejected, e.g. stale/duplicate). Log the
        // body so future diagnostic reports show which one it was, then tell the
        // user it's a verification hiccup — not a generic "server error" — since
        // the Turnstile widget self-heals and a retry usually succeeds.
        e is HttpException && e.code() == 403 -> {
            val body = e.response()?.errorBody()?.string() ?: ""
            Timber.w("Turnstile verification rejected request (HTTP 403): %s", body)
            context.getString(R.string.error_verification)
        }
        // 422 request validation: the realistic client-controllable cause is an
        // over-long message. Tell the user to shorten it rather than showing a
        // generic server error.
        e is HttpException && e.code() == 422 ->
            context.getString(R.string.error_message_too_long, _uiState.value.maxMessageLength)
        e is HttpException ->
            context.getString(R.string.error_server)
        e is IOException ->
            context.getString(R.string.error_network)
        else ->
            context.getString(R.string.error_generic)
    }
}
