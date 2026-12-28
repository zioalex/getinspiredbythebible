"""
Chat Service - Orchestrates Bible-grounded conversations.

This service combines scripture search, LLM generation, and
conversation management to create meaningful spiritual dialogues.
"""

import asyncio
import hashlib
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any, AsyncIterator, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from feedback.blocked_samples import _hash_session_id
from feedback.retrieval_misses import (
    RetrievalTrace,
    best_score,
    classify_miss,
    embedding_identity,
    keys_from_reference_strings,
    pool_keys,
    refs_outside_pool,
    resolve_low_score_threshold,
    sanitize_expansion_terms,
    schedule_retrieval_miss,
    top_refs_for,
    topics_for_record,
)
from providers import ChatMessage, EmbeddingProvider, LLMProvider
from providers.embedding_resilience import CircuitOpenError as EmbeddingCircuitOpenError
from providers.factory import effective_llm_model
from scripture import ScriptureSearchService, SearchResults
from utils.content_safety import get_content_safety_service
from utils.crisis_resources import (
    build_crisis_payload,
    build_minimal_crisis_payload,
    classify_crisis,
    normalize_country_code,
    render_markdown_fallback,
    resolve_country,
)
from utils.db_retry import is_disconnection_error, run_with_disconnect_retry
from utils.identifiers import SESSION_ID_MAX_LENGTH, SESSION_ID_PATTERN
from utils.language import (
    detect_language,
    detect_language_confident,
    get_model_override_for_language,
    get_translation_info,
    resolve_translation,
)
from utils.logging_config import get_logger
from utils.loose_mismatches import (
    KEPT_QUOTE_LOG_MESSAGE,
    LOOSE_MISMATCH_LOG_MESSAGE,
    REPLACED_QUOTE_LOG_MESSAGE,
    quote_outcomes,
    schedule_loose_mismatches,
)
from utils.metrics import (
    chat_clarification_requested_counter,
    chat_crisis_card_shown_counter,
    chat_cultural_tone_applied_counter,
    chat_finalize_counter,
    chat_follow_ups_suppressed_counter,
    chat_scripture_unavailable_counter,
    chat_verseless_responses_counter,
    scripture_pipeline_errors_counter,
    verse_grounding_corrections_counter,
    verse_grounding_duration_histogram,
    verse_grounding_loose_mismatches_counter,
    verse_grounding_paraphrase_detections_counter,
    verse_grounding_quotes_checked_counter,
)
from utils.text_validation import Utf8Str
from utils.timing import format_timings, record_stage, timed_stage
from utils.verse_parser import (
    VerseReference,
    extract_all_references,
    extract_citation_spans,
    extract_references,
    is_verse_lookup_request,
    parse_structured_citations,
)

from .challenge import is_challenge_message
from .follow_ups import format_follow_ups_trailer, sanitize_follow_ups, split_follow_ups
from .prompts import (
    CLARIFICATION_PROMPT,
    FOLLOW_UP_SUGGESTIONS_GUIDANCE,
    OFF_TOPIC_PROMPT,
    build_search_context_prompt,
    detect_intent_prompt,
    get_blocked_response,
    get_challenge_turn_note,
    get_compassionate_addendum,
    get_follow_ups_only_prompt,
    get_pastoral_register_note,
    get_prayer_lookup_prompt,
    get_scripture_unavailable_response,
    get_system_prompt,
    get_verse_lookup_prompt,
)
from .topics import detect_topics
from .verse_grounding import count_checked_quotes, ground_response

logger = get_logger(__name__)

# Upper bound on how many verses a single cited range may expand to when
# resolving cited verses for the client "Cited" panel. Guards against an LLM
# emitting an absurd range (e.g. "Psalm 119:1-176") triggering a huge fetch.
MAX_RANGE_SPAN = 50


# Intents that indicate the user is actually seeking scripture/biblical guidance, as
# opposed to greetings or small talk (GENERAL) or off-topic (OFF_TOPIC, handled
# separately). Used by the fail-closed grounding guard (BITB-058): we only tell the
# user "scripture unavailable" for requests that genuinely expect verses.
SCRIPTURE_SEEKING_INTENTS = frozenset({"COMFORT", "GUIDANCE", "CURIOSITY", "VERSE_LOOKUP"})

# Intents that indicate the person is asking for comfort or a life decision --
# the only intents that ever receive the BITB-151 pastoral-register addendum
# (see ChatService._wants_cultural_tone). Informational intents (CURIOSITY,
# VERSE_LOOKUP, NEEDS_CLARIFICATION, OFF_TOPIC) and the GENERAL catch-all are
# deliberately excluded per the story's v1 scope.
PASTORAL_TONE_INTENTS = frozenset({"COMFORT", "GUIDANCE"})


# Re-exported from utils.db_retry for backward compatibility — this used to be
# defined locally; callers/tests importing `chat.service._is_disconnection_error`
# keep working unchanged. New call sites should import from utils.db_retry directly.
_is_disconnection_error = is_disconnection_error


# BITB-296: bounds for the untrusted ``follow_ups`` echo on a history entry. Deliberately
# looser than ``chat.follow_ups._MAX_FOLLOW_UP_LEN`` (120): ``sanitize_follow_ups`` DROPS
# items longer than 120, so truncating to 120 here would turn an over-long (previously
# dropped) chip into an accepted one. Truncating to 200 keeps over-long items > 120 and
# therefore still dropped by the sanitizer.
_MAX_HISTORY_FOLLOW_UPS = 5
_MAX_HISTORY_FOLLOW_UP_CHARS = 200


class ConversationMessage(BaseModel):
    """A message in the conversation."""

    # BITB-296: only the two roles a client can legitimately replay. Anything else
    # (system/tool/"User"/"") would be forwarded to the LLM as a forged turn -> 422.
    role: Literal["user", "assistant"]
    content: Utf8Str
    # BITB-254: the chips shown under this assistant message, echoed back by the
    # client so the server can re-attach the FOLLOWUPS trailer to history. Untrusted
    # input -- re-sanitized in _build_messages. Optional: old clients omit it.
    follow_ups: list[Utf8Str] | None = None

    @field_validator("content", mode="before")
    @classmethod
    def _truncate_content(cls, v: Any) -> Any:
        """Truncate over-long history content (BITB-296); non-str still fails validation."""
        if isinstance(v, str):
            # Read at call time so tests/ops overrides apply. str slicing is by code point.
            return v[: max(settings.max_history_message_length, 0)]
        return v

    @field_validator("follow_ups", mode="before")
    @classmethod
    def _bound_follow_ups(cls, v: Any) -> Any:
        """Drop extra chips and truncate over-long ones (BITB-296); non-list is rejected."""
        if isinstance(v, list):
            return [
                item[:_MAX_HISTORY_FOLLOW_UP_CHARS] if isinstance(item, str) else item
                for item in v[:_MAX_HISTORY_FOLLOW_UPS]
            ]
        return v


def _trim_history_value(v: Any) -> Any:
    """Keep only the last ``max_conversation_history`` entries (shared, BITB-296/320)."""
    if isinstance(v, list):
        keep = settings.max_conversation_history
        return v[-keep:] if keep > 0 else []
    return v


class ChatRequest(BaseModel):
    """Request to the chat endpoint."""

    message: str = Field(..., min_length=1, max_length=settings.max_message_length)
    conversation_history: list[ConversationMessage] = []
    include_search: bool = True  # Whether to search scripture first
    preferred_translation: Utf8Str | None = None  # User's preferred translation code
    session_id: str | None = Field(
        default=None, max_length=SESSION_ID_MAX_LENGTH, pattern=SESSION_ID_PATTERN
    )  # Optional session identifier for tracking
    language: str | None = Field(
        default=None, max_length=10
    )  # Explicit language code from the client (e.g. "it", "de"). When present,
    # overrides server-side language detection so responses are always in the
    # user's chosen language regardless of what language they type in.
    # BITB-255: ISO 3166-1 alpha-2 country the client believes the user is in (locale region
    # or the user's pick in the crisis card). Only used to choose emergency / crisis numbers;
    # never stored. Invalid values are dropped (not rejected) so a malformed region can never
    # turn a crisis message into an HTTP 422.
    region: str | None = None
    region_override: bool = False  # True when the user picked `region` in the crisis card
    supports_crisis_card: bool = False  # Client renders `crisis_resources`; skip markdown fallback

    @field_validator("conversation_history", mode="before")
    @classmethod
    def _trim_history(cls, v: Any) -> Any:
        """Keep only the last ``max_conversation_history`` entries BEFORE entry validation.

        BITB-296: only that tail ever reaches the LLM (see ``_build_messages``), so
        trimming first makes a 5,000-entry request cost nothing. Consequences: an invalid
        role in a trimmed-away entry is not rejected (it never reaches the LLM); an invalid
        role inside the kept window is a 422; ``len(request.conversation_history)`` is now
        capped at the setting (only used as 0 vs >0 by clarification, plus log fields).
        """
        return _trim_history_value(v)

    @field_validator("region", mode="before")
    @classmethod
    def normalize_region(cls, v: object) -> str | None:
        """Upper-case a valid alpha-2 region; anything else becomes None."""
        return normalize_country_code(v) if isinstance(v, str) else None

    @field_validator("message")
    @classmethod
    def validate_message_content(cls, v: str) -> str:
        """Strip whitespace and validate message is not empty."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("Message cannot be empty or whitespace only")
        return stripped


class FinalizeRequest(BaseModel):
    """BITB-320: recover chips + verses for a reply whose ``completion`` event never arrived."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=settings.max_message_length)
    assistant_text: str = Field(..., min_length=1, max_length=settings.max_history_message_length)
    conversation_history: list[ConversationMessage] = []
    preferred_translation: Utf8Str | None = None
    language: str | None = Field(default=None, max_length=10)
    session_id: str | None = Field(
        default=None, max_length=SESSION_ID_MAX_LENGTH, pattern=SESSION_ID_PATTERN
    )
    message_id: str | None = Field(default=None, max_length=64)
    reason: Literal["eof", "error_event", "network_error", "timeout"]
    platform: Literal["web", "android", "ios"] = "web"

    @field_validator("conversation_history", mode="before")
    @classmethod
    def _trim_history(cls, v: Any) -> Any:
        """Same BITB-296 tail-trim as ``ChatRequest`` before entry validation."""
        return _trim_history_value(v)

    @field_validator("message_id", mode="after")
    @classmethod
    def _valid_message_id(cls, v: str | None) -> str | None:
        """Ignore (drop) a malformed message id rather than rejecting the recovery."""
        if v is None:
            return None
        try:
            return str(uuid.UUID(v))
        except ValueError:
            return None


class FinalizeResponse(BaseModel):
    """Same fields as a stream ``completion`` event, plus ``truncated`` (BITB-320)."""

    verses_cited: list[str] = []
    resolved_verses: list[dict] = []
    citations: list[dict] = []
    corrected_message: str | None = None
    corrections: list[dict] | None = None
    follow_ups: list[str] | None = None
    truncated: bool = False


class ChatResponse(BaseModel):
    """Response from the chat endpoint."""

    message_id: str  # Unique ID for feedback tracking
    message: str
    scripture_context: SearchResults | None = None
    provider: str
    model: str
    detected_translation: str | None = None
    translation_info: dict | None = None
    language_suggestion: str | None = None  # Detected language differs from selected UI language
    follow_ups: list[str] = []  # BITB-080: suggested next questions, in the user's voice
    crisis_resources: dict | None = None  # BITB-255: hotline card payload on a crisis turn


# BITB-320: a reply cut inside its trailer leaves "<!-- FOLLOWUPS: ..." (or a bare "<!-- FOL")
# with no closing "-->". Shared rule across backend/web/Android: drop an unterminated "<!--"
# tail to end of text whatever follows the opener, and a dangling "<!-", "<!" or "<" at the
# very end; leading whitespace is consumed so the result is right-trimmed.
_UNTERMINATED_TRAILER = re.compile(r"\s*(?:<!--(?:(?!-->).)*|<(?:!-?)?)\Z", re.DOTALL)
# Case/spacing-tolerant, like the clients' strippers (BITB-320 verification): `<!--VERSES:`
# or `<!-- followups :` still count as the model's end-of-answer trailer.
_TRAILER_MARKER_RE = re.compile(r"<!--\s*(?:VERSES|FOLLOWUPS)\s*:", re.IGNORECASE)
_SENTENCE_FINAL = ".!?\u2026\u3002\uff01\uff1f\u061f\u0964"
_CLOSERS = "\"'\u201d\u2019\u00bb\u300d\u300f\u3011)]\uff09\u3015}*_` "


def _looks_truncated(text: str) -> bool:
    """BITB-320: True when a reply has no trailer marker and ends mid-sentence."""
    if _TRAILER_MARKER_RE.search(text):
        return False
    tail = text.rstrip().rstrip(_CLOSERS)
    return not tail or tail[-1] not in _SENTENCE_FINAL


@dataclass
class _SafetyOutcome:
    """Result from _check_content_safety — replaces the old raise-or-return-bool pattern."""

    allowed: bool
    compassionate: bool
    reason: str
    categories: dict[str, int]
    is_help_seeking: bool = (
        False  # BITB-255: safety pipeline flagged help-seeking (even if blocked)
    )
    violated_categories: list[str] = field(default_factory=list)  # BITB-258: Llama Guard S-codes


class ChatService:
    """
    Service for Bible-grounded chat conversations.

    Orchestrates:
    1. Scripture search based on user message
    2. Context building from search results
    3. LLM generation with grounding
    4. Response formatting
    """

    def __init__(
        self,
        db_session: AsyncSession,
        llm_provider: LLMProvider,
        embedding_provider: EmbeddingProvider,
    ):
        self.db_session = db_session
        self.llm = llm_provider
        self.embedding = embedding_provider
        self.search_service = ScriptureSearchService(db_session, embedding_provider)
        # Per-request timing context read by the @timed_stage decorator. Set at the top
        # of chat()/chat_stream(); a fresh ChatService is created per request
        # (api/routes/chat.py), so these are safe to keep on the instance.
        self._timings: dict[str, float] | None = None
        self._stage_attrs: dict | None = None
        self._active_stages: set[str] = set()

    @timed_stage("intent")
    async def _detect_intent(self, message: str, model_override: str | None = None) -> str:
        """
        Classify user intent with a fast LLM call.

        Returns one of: COMFORT, GUIDANCE, CURIOSITY, VERSE_LOOKUP, NEEDS_CLARIFICATION,
        OFF_TOPIC, GENERAL. On any error, returns "GENERAL" (fail-open).
        """
        try:
            messages = [
                ChatMessage(role="system", content="You are an intent classifier."),
                ChatMessage(role="user", content=detect_intent_prompt(message)),
            ]
            response = await self.llm.chat(
                messages=messages,
                temperature=0.0,
                max_tokens=20,
                model_override=model_override,
            )
            intent = response.content.strip().upper().split()[0]
            valid = {
                "COMFORT",
                "GUIDANCE",
                "CURIOSITY",
                "VERSE_LOOKUP",
                "NEEDS_CLARIFICATION",
                "OFF_TOPIC",
                "GENERAL",
            }
            if intent not in valid:
                logger.warning("Unexpected intent classification: %s", intent)
                return "GENERAL"
            logger.info("Intent detected", extra={"intent": intent})
            return intent
        except Exception as e:
            logger.warning("Intent detection failed, defaulting to GENERAL: %s", e)
            return "GENERAL"

    @timed_stage("content_safety")
    async def _check_content_safety(
        self,
        message: str,
        detected_language: str,
        session_id: str | None,
        context: str = "chat",
        record_sample: bool = True,
        message_id: str | None = None,
    ) -> _SafetyOutcome:
        """
        Check message for harmful content.

        Args:
            message: The user's message to check
            detected_language: ISO language code detected from message
            session_id: Session identifier for logging
            context: Context label for log messages (e.g., 'chat' or 'chat stream')
            record_sample: When False (BITB-320 finalize re-check) a blocked message is not
                stored as a blocked sample and the violation is logged at INFO, so a recovery
                never double-records a turn the original request already recorded.
            message_id: Chat message id of this turn; stored on the blocked sample so user
                feedback on the synthetic reply can be joined to it (BITB-399).

        Returns:
            _SafetyOutcome with allowed/compassionate flags and reason.
            Never raises — callers handle blocked content by streaming a synthetic response.
        """
        if not settings.content_safety_enabled:
            return _SafetyOutcome(
                allowed=True, compassionate=False, reason="disabled", categories={}
            )

        safety_service = get_content_safety_service()
        safety_result = await safety_service.check(message, detected_language)
        text_hash = hashlib.sha256(message.encode()).hexdigest()[:16]

        if not safety_result.allowed:
            log_extra = {
                "text_hash": text_hash,
                "language": detected_language,
                "reason": safety_result.reason,
                "categories": safety_result.categories,
                "session_id": session_id,
            }
            if record_sample:
                logger.warning(f"Content safety violation in {context}", extra=log_extra)
                # Best-effort capture for filter tuning (no PII, TTL-bounded).
                try:
                    from feedback.blocked_samples import record_blocked_sample

                    await record_blocked_sample(
                        message=message,
                        stage="content_safety",
                        categories=safety_result.categories,
                        language=detected_language,
                        session_id=session_id,
                        decided_by=safety_result.decided_by,
                        reason=safety_result.reason,
                        violated_categories=safety_result.violated_categories,
                        message_id=message_id,
                    )
                except Exception:
                    pass
            else:
                logger.info(f"Content safety re-check blocked in {context}", extra=log_extra)
            return _SafetyOutcome(
                allowed=False,
                compassionate=False,
                reason=safety_result.reason,
                categories=safety_result.categories,
                is_help_seeking=safety_result.is_help_seeking,
                violated_categories=safety_result.violated_categories,
            )

        if safety_result.compassionate_response_needed:
            logger.info(
                f"Help-seeking message detected in {context}, injecting compassionate prompt",
                extra={"text_hash": text_hash, "language": detected_language},
            )

        return _SafetyOutcome(
            allowed=True,
            compassionate=safety_result.compassionate_response_needed,
            reason=safety_result.reason,
            categories=safety_result.categories,
            is_help_seeking=safety_result.is_help_seeking,
        )

    def _crisis_payload(
        self,
        safety: _SafetyOutcome,
        request: ChatRequest,
        language: str,
        client_country: str | None,
    ) -> dict | None:
        """BITB-255: build the crisis-card payload for a self-harm / threat turn, else None.

        Never raises (a registry problem degrades to the international link only) and never
        logs message text or the country.
        """
        kind = classify_crisis(safety)
        if kind is None:
            return None
        country_source = "none"
        try:
            country, country_source = resolve_country(
                client_country, request.region, language, request.region_override
            )
            payload = build_crisis_payload(kind, country, country_source, language)
        except Exception:
            logger.exception("Crisis registry unavailable; sending international link only")
            payload = build_minimal_crisis_payload(kind)
        chat_crisis_card_shown_counter.add(
            1,
            {
                "kind": kind.value,
                "language": language,
                "country_source": country_source,
                "path": "llm" if safety.allowed else "blocked",
            },
        )
        logger.info(
            "Crisis card attached",
            extra={
                "kind": kind.value,
                "language": language,
                "country_source": country_source,
                "path": "llm" if safety.allowed else "blocked",
            },
        )
        return payload

    @staticmethod
    def _crisis_fallback_markdown(crisis: dict | None, language: str, request: ChatRequest) -> str:
        """Registry-rendered hotline list for clients that do not render the card."""
        if not crisis or request.supports_crisis_card:
            return ""
        return render_markdown_fallback(crisis, language)

    @classmethod
    def _crisis_fallback_suffix(
        cls, crisis: dict | None, language: str, request: ChatRequest
    ) -> str:
        """Text appended after LLM output on a crisis turn for clients without the card.

        Empty when there is no crisis or the client renders the structured card. Old clients
        would otherwise lose every number on the allowed (compassionate) path.
        """
        markdown = cls._crisis_fallback_markdown(crisis, language, request)
        return f"\n\n{markdown}" if markdown else ""

    async def _expand_query(
        self, user_message: str, language: str, model_override: str | None = None
    ) -> str:
        """
        Expand user query with related biblical themes and concepts using LLM.

        Uses low temperature for consistent expansion results.
        Falls back to original message on any error (fail-open).
        """
        expansion_prompt = f"""You are helping expand a search query to find thematically relevant Bible verses.

User's message: "{user_message}"
Language: {language}

First, identify the ONE or TWO central spiritual or emotional themes the person is \
actually expressing (for example: anxiety, grief, forgiveness, guidance, hope, \
loneliness). Stay anchored to those core themes — do NOT drift into loosely related \
topics, because off-theme terms pull in irrelevant verses and hurt search quality.

Then build a focused expanded query that stays on theme, including:
- The core emotion(s)/feeling(s) actually present in the message
- The closely related biblical themes they map to (e.g. anxiety → God's peace, trust, \
"do not be afraid"; grief → comfort, hope, God's nearness; guilt → forgiveness, grace)
- Scriptural vocabulary and synonyms for those themes
- The concrete life situation the person is facing

- When the message names a specific Bible passage, book, or figure (e.g. Amos, \
Isaiah, the prophets), include that passage's key theological themes — for the \
prophetic books this often means prophetic indictment, divine judgment, justice, \
and covenant faithfulness
- When the message touches on injustice, poverty, oppression, exploitation, or \
inequality, include social-justice and prophetic-justice themes (the cry of the \
poor, oppression of the needy, righteous judgment) — these are core biblical \
concerns, not off-theme drift

Prefer depth on the real theme over breadth: a tight set of on-theme terms retrieves \
better verses than a long, scattered list. Use recognizable scriptural wording.

Respond ONLY with the expanded query text in {language}, no explanation.
Keep it under 120 words."""

        start_time = time.time()
        try:
            response = await self.llm.chat(
                messages=[ChatMessage(role="user", content=expansion_prompt)],
                temperature=0.3,
                max_tokens=150,
                model_override=model_override,
            )
            expanded = response.content.strip()
            expansion_time_ms = int((time.time() - start_time) * 1000)

            logger.info(
                "Query expansion completed",
                extra={
                    "original_query_chars": len(user_message),
                    "expanded_query_chars": len(expanded),
                    "language": language,
                    "expansion_time_ms": expansion_time_ms,
                },
            )
            return expanded
        except Exception as e:
            logger.warning("Query expansion failed, using original query: %s", e)
            return user_message

    @timed_stage("query_expansion")
    async def _build_expansion_embeddings(
        self,
        message: str,
        detected_language: str,
        model_override: str | None = None,
        trace: RetrievalTrace | None = None,
    ) -> tuple[list[list[float]] | None, str | None]:
        """Expand the query and embed the expansion for multi-embedding search.

        Returns ``(extra_embeddings, expanded_text)``: the extra embeddings to feed
        into semantic search and the expansion text whose content words also join the
        hybrid keyword query (BITB-403). ``(None, None)`` when expansion produced
        nothing new; ``(None, expanded_text)`` when only the embedding step failed
        (the keyword query can still use the text). Timed as the ``query_expansion``
        stage.

        Fails open to ``None`` (search proceeds on the original-query embedding
        alone) when the embedding provider's circuit breaker is open — same
        degrade shape as any other transient failure here, just with a clearer
        log line so an open breaker isn't confused with a generic embed error.
        """
        expanded_query = await self._expand_query(message, detected_language, model_override)
        if expanded_query == message:
            return None, None
        if trace is not None:
            # Transient, in-memory only: sanitized to keywords by the miss hook, never stored.
            trace.expansion_text = expanded_query
        try:
            expansion_embed_response = await self.embedding.embed(expanded_query)
        except EmbeddingCircuitOpenError as e:
            logger.warning(
                "Embedding circuit breaker open, skipping query expansion embedding: %s", e
            )
            return None, expanded_query
        extra_embeddings = [expansion_embed_response.embedding]
        logger.info(
            "Query expansion embeddings generated",
            extra={"num_extra_embeddings": len(extra_embeddings)},
        )
        return extra_embeddings, expanded_query

    @timed_stage("embedding")
    async def _embed_query(self, text: str) -> list[float]:
        """Embed ``text`` for semantic search, recorded as the ``embedding`` stage.

        Extracted so the original-query embedding can run concurrently with query
        expansion in ``_search_scripture`` instead of serially inside the search
        service, trimming one embedding round-trip off TTFT. Timing it as its own
        stage makes the embed cost observable and lets us confirm the overlap:
        ``retrieval`` should reflect ``max(embedding, query_expansion)`` rather than
        their sum.

        Raises ``CircuitOpenError`` (providers/embedding_resilience.py) when the
        embedding provider's breaker is open; the caller (``_search_scripture``)
        catches this like any other search failure and degrades to a verse-less
        response.
        """
        response = await self.embedding.embed(text)
        return response.embedding

    def _detect_topics(self, message: str, language: str | None) -> list[str]:
        """
        Detect biblical topics in user message using keyword-based mapping.

        Fast whole-word keyword scan in the request ``language``, no LLM call.
        Returns list of topic names (``[]`` for languages without keywords).
        """
        topics = detect_topics(message, language)
        if topics:
            logger.info(
                "Topics detected for boosting",
                extra={"detected_topics": topics, "message_length": len(message)},
            )
        return topics

    async def chat(
        self, request: ChatRequest, *, client_country: str | None = None
    ) -> ChatResponse:
        """
        Process a chat request and generate a Bible-grounded response.

        Args:
            request: Chat request with message and optional history

        Returns:
            ChatResponse with generated message and context
        """
        total_start = time.time()
        timings: dict[str, float] = {}
        stage_attrs = {"stream": False, "provider": settings.llm_provider}
        # Activate the per-request timing context read by @timed_stage-decorated methods.
        self._timings = timings
        self._stage_attrs = stage_attrs
        self._active_stages = set()
        # Track session interactions (history_count + 1 = total messages in session)
        session_message_count = len(request.conversation_history) + 1
        logger.info(
            "Processing chat request",
            extra={
                "session_id": request.session_id,
                "session_message_count": session_message_count,
                "message_length": len(request.message),
                "history_count": len(request.conversation_history),
                "include_search": request.include_search,
            },
        )

        # Resolve translation: user preference > language detection > default
        detected_language = detect_language(request.message)
        # Use the client-supplied language when present; fall back to auto-detection.
        # This ensures the AI always responds in the language the user selected in the
        # app, even when they type their question in a different language.
        effective_language = request.language if request.language else detected_language
        translation = resolve_translation(request.preferred_translation, effective_language)
        translation_info = get_translation_info(translation)
        model_override = get_model_override_for_language(effective_language)
        # Suggest a language switch only when the user explicitly set a UI language,
        # we're confident the message is in a *different* language, and confidence
        # is high enough to avoid false positives on short/ambiguous text.
        _confident_lang = detect_language_confident(request.message)
        language_suggestion = (
            _confident_lang
            if (request.language and _confident_lang and _confident_lang != request.language)
            else None
        )
        logger.info(
            "Language detection and translation resolution",
            extra={
                "detected_language": detected_language,
                "client_language": request.language,
                "effective_language": effective_language,
                "translation": translation,
                "user_preference": request.preferred_translation,
                "model_override": model_override,
                "message_chars": len(request.message),
            },
        )

        # Content safety check BEFORE LLM call (timed via @timed_stage on the method)
        # BITB-399: the id is minted before the check so a blocked sample and the synthetic
        # reply the user can rate share it.
        message_id = str(uuid.uuid4())
        safety = await self._check_content_safety(
            request.message,
            effective_language,
            request.session_id,
            context="chat",
            message_id=message_id,
        )
        # BITB-255: decide the hotline card right after the safety check so every
        # return path below carries it (and a later failure cannot lose it).
        crisis = self._crisis_payload(safety, request, effective_language, client_country)
        if not safety.allowed:
            return self._build_blocked_response(
                safety,
                effective_language,
                translation,
                translation_info,
                crisis=crisis,
                crisis_markdown=self._crisis_fallback_markdown(crisis, effective_language, request),
                message_id=message_id,
            )

        # Intent detection: classify before scripture search
        detected_intent = "GENERAL"
        if settings.content_filter_intent_detection:
            detected_intent = await self._detect_intent(request.message, model_override)
            if detected_intent == "OFF_TOPIC":
                return await self._handle_off_topic(
                    request,
                    effective_language,
                    translation,
                    translation_info,
                    total_start,
                    model_override,
                    compassionate_mode=safety.compassionate,
                    crisis_resources=crisis,
                    crisis_suffix=self._crisis_fallback_suffix(crisis, effective_language, request),
                )

        # Check if this is a verse/prayer lookup request
        is_verse_lookup = is_verse_lookup_request(request.message)
        verse_refs, prayer_ref = extract_references(request.message)

        if is_verse_lookup:
            logger.info(
                "Detected verse lookup request",
                extra={
                    "verse_refs": [str(v) for v in verse_refs],
                    "prayer_ref": prayer_ref.name if prayer_ref else None,
                },
            )

        # BITB-078: a first-turn message too vague to answer gets one clarifying
        # question instead of a guessed full response.
        if self._wants_clarification(
            detected_intent,
            is_verse_lookup,
            safety.compassionate,
            len(request.conversation_history),
        ):
            return await self._handle_needs_clarification(
                request,
                effective_language,
                translation,
                translation_info,
                total_start,
                model_override,
                language_suggestion,
                crisis_resources=crisis,
                crisis_suffix=self._crisis_fallback_suffix(crisis, effective_language, request),
            )

        # Step 1: Search for relevant scripture (if enabled; timed via @timed_stage)
        retrieval_trace = RetrievalTrace()
        scripture_context, search_context_prompt = await self._search_scripture(
            request,
            translation,
            verse_refs,
            is_verse_lookup,
            detected_language=effective_language,
            model_override=model_override,
            trace=retrieval_trace,
        )

        # Fail-closed grounding guard (BITB-058): a scripture-seeking request that
        # could not be grounded in any verse gets an honest "try again" message
        # instead of an ungrounded answer.
        if self._scripture_grounding_unavailable(
            request, detected_intent, is_verse_lookup, scripture_context
        ):
            chat_scripture_unavailable_counter.add(1, {"language": effective_language})
            self._retrieval_miss_hook(
                request=request,
                ctx=scripture_context,
                trace=retrieval_trace,
                intent=detected_intent,
                is_verse_lookup=is_verse_lookup,
                language=effective_language,
                translation=translation,
                cited_refs=[],
                safety=safety,
                crisis=crisis,
            )
            logger.warning(
                "Scripture unavailable for a grounding-required request; returning a "
                "fail-closed message instead of an ungrounded answer",
                extra={"intent": detected_intent, "language": effective_language},
            )
            record_stage(timings, "total", (time.time() - total_start) * 1000, stage_attrs)
            return ChatResponse(
                message_id=str(uuid.uuid4()),
                message=get_scripture_unavailable_response(effective_language)
                + self._crisis_fallback_suffix(crisis, effective_language, request),
                scripture_context=None,
                provider=settings.llm_provider,
                model=effective_llm_model(settings),
                detected_translation=translation,
                translation_info=translation_info,
                language_suggestion=language_suggestion,
                crisis_resources=crisis,
            )

        # Step 2: Build the message list
        prompt_type = self._determine_prompt_type(is_verse_lookup, prayer_ref)
        cultural_tone = self._cultural_tone_gate(detected_intent, effective_language)

        messages = self._build_messages(
            user_message=request.message,
            history=request.conversation_history,
            search_context=search_context_prompt,
            language_code=effective_language,
            prompt_type=prompt_type,
            compassionate_mode=safety.compassionate,
            supports_crisis_card=request.supports_crisis_card,
            follow_ups_enabled=self._wants_follow_ups(safety.compassionate),
            cultural_tone_enabled=cultural_tone,
            challenge_turn=self._is_challenge_turn(request),
        )

        # Step 3: Generate response
        llm_start = time.time()
        try:
            logger.debug("Sending request to LLM provider")
            response = await self.llm.chat(
                messages=messages,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                model_override=model_override,
            )
            llm_duration = time.time() - llm_start
            record_stage(timings, "generation", llm_duration * 1000, stage_attrs)
            logger.info(
                "LLM response received",
                extra={
                    "provider": response.provider,
                    "model": response.model,
                    "response_length": len(response.content),
                    "duration_seconds": f"{llm_duration:.2f}",
                },
            )
        except Exception as e:
            logger.error(
                "LLM provider error",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "provider": settings.llm_provider,
                    "model": effective_llm_model(settings),
                },
            )
            raise

        total_duration = time.time() - total_start
        logger.info(
            "Chat request completed",
            extra={"total_duration_seconds": f"{total_duration:.2f}"},
        )

        if "Not from the Bible" in response.content[:120] and len(response.content) < 300:
            logger.warning(
                "Possible truncated prayer response: source disclaimer present but body is short",
                extra={"response_preview": response.content[:200]},
            )

        # BITB-080: strip the FOLLOWUPS trailer before grounding sees it -- exactly
        # as the streaming path does, so grounding's internal citation resolution
        # never encounters a suggested question mentioning a verse.
        body, follow_up_candidates = split_follow_ups(response.content)

        # Ground the response: rewrite any fabricated/mismatched inline verse
        # quote to the canonical DB text before returning it to the client.
        message, _ = await self._apply_verse_grounding(
            body, scripture_context, translation, effective_language
        )
        # BITB-255: clients without the crisis card get the verified numbers appended
        # after grounding, so neither the model nor grounding can drop them.
        message += self._crisis_fallback_suffix(crisis, effective_language, request)

        cited_refs = extract_all_references(message)
        cited_set = {str(ref) for ref in cited_refs}
        self._retrieval_miss_hook(
            request=request,
            ctx=scripture_context,
            trace=retrieval_trace,
            intent=detected_intent,
            is_verse_lookup=is_verse_lookup,
            language=effective_language,
            translation=translation,
            cited_refs=cited_refs,
            safety=safety,
            crisis=crisis,
        )
        cited_set |= self._history_cited_refs(request.conversation_history)
        follow_ups = self._filter_fabricated_follow_ups(
            follow_up_candidates, cited_set, safety.compassionate
        )
        self._record_follow_ups_outcome(
            enabled=self._wants_follow_ups(safety.compassionate),
            trailer_present=body != response.content,
            candidates=follow_up_candidates,
            follow_ups=follow_ups,
            language=effective_language,
            history=request.conversation_history,
        )

        # AC2 (BITB-055): emit the same silent-degradation SLI as the streaming
        # path (chat_stream) so a retrieval outage affecting non-stream clients
        # isn't invisible to the chat_verseless_responses alert. This path has
        # no resolved_verses local (grounding resolves them internally without
        # returning the list), so the signal is scoped to "search was attempted
        # but scripture_context came back empty" rather than also requiring
        # zero resolved citations.
        if request.include_search and not (scripture_context and scripture_context.verses):
            chat_verseless_responses_counter.add(1, {"language": effective_language})

        record_stage(timings, "total", (time.time() - total_start) * 1000, stage_attrs)
        logger.info(
            "chat_stage_timings %s",
            format_timings(timings),
            extra={"timings_ms": timings, "stream": False},
        )

        return ChatResponse(
            message_id=message_id,
            message=message,
            scripture_context=scripture_context,
            provider=response.provider,
            model=response.model,
            detected_translation=translation,
            translation_info=translation_info,
            language_suggestion=language_suggestion,
            follow_ups=follow_ups,
            crisis_resources=crisis,
        )

    def _retrieval_miss_hook(
        self,
        *,
        request: ChatRequest,
        ctx: SearchResults | None,
        trace: RetrievalTrace,
        intent: str,
        is_verse_lookup: bool,
        language: str,
        translation: str,
        cited_refs: list,
        safety: "_SafetyOutcome",
        crisis: object,
    ) -> None:
        """BITB-256: classify and (best-effort) record a weak/failed retrieval for this turn.

        Synchronous and never raises: classification is in-memory, and the DB write is a
        fire-and-forget task, so the reply path pays no latency. Skipped for crisis /
        compassionate turns and when search was off. Off-topic, clarification and blocked
        turns return before search runs, so they never reach this hook.
        """
        try:
            if (
                not settings.retrieval_miss_capture_enabled
                or not request.include_search
                or crisis is not None
                or safety.compassionate
            ):
                return
            pool = pool_keys(ctx, trace.passage_context_keys)
            outside = refs_outside_pool(
                cited_refs, pool, self._history_cited_refs(request.conversation_history)
            )
            threshold = resolve_low_score_threshold(trace.retrieval_mode)
            reasons = classify_miss(
                ctx=ctx,
                trace=trace,
                intent=intent,
                is_verse_lookup=is_verse_lookup,
                threshold=threshold,
                outside=outside,
            )
            if not reasons:
                return
            provider, model = embedding_identity()
            schedule_retrieval_miss(
                reasons=reasons,
                intent=intent[:32],
                language=language[:10],
                translation=translation[:20],
                topics=topics_for_record(request.message, language),
                expansion_terms=sanitize_expansion_terms(trace.expansion_text, request.message),
                top_refs=top_refs_for(ctx),
                top_score=best_score(ctx),
                threshold=round(threshold, 4),
                cited_outside_pool=outside,
                retrieval_mode=trace.retrieval_mode,
                embedding_provider=provider[:32],
                embedding_model=model[:100],
                session_id_hash=_hash_session_id(request.session_id),
                persist=not trace.search_failed,
            )
        except Exception as exc:  # noqa: BLE001 - diagnostics must never affect the reply
            logger.debug("retrieval miss hook failed: %s", type(exc).__name__)

    def _scripture_grounding_unavailable(
        self,
        request: ChatRequest,
        detected_intent: str,
        is_verse_lookup: bool,
        scripture_context: SearchResults | None,
    ) -> bool:
        """True when a scripture-seeking request could not be grounded in any verse.

        Fail-closed guard (BITB-058): for a request that genuinely seeks scripture we
        would rather tell the user retrieval is unavailable than answer without any
        verses — the product's value is being grounded on the Bible. Hard failures
        (``scripture_context is None``) and successful-but-empty retrieval both count
        as unavailable. Greetings / small talk (GENERAL) and off-topic messages are
        exempt so we never nag when no citation was expected.
        """
        if not settings.require_scripture_grounding:
            return False
        if not request.include_search:
            return False
        scripture_seeking = is_verse_lookup or detected_intent in SCRIPTURE_SEEKING_INTENTS
        if not scripture_seeking:
            return False
        return scripture_context is None or not (
            scripture_context.verses or scripture_context.passages
        )

    async def _handle_off_topic(
        self,
        request: ChatRequest,
        detected_language: str,
        translation: str,
        translation_info: dict | None,
        total_start: float,
        model_override: str | None = None,
        compassionate_mode: bool = False,
        crisis_resources: dict | None = None,
        crisis_suffix: str = "",
    ) -> ChatResponse:
        """Generate a warm redirect response for off-topic messages, skipping scripture search."""
        logger.info("Off-topic message detected, skipping scripture search")
        messages = self._build_messages(
            user_message=request.message,
            history=request.conversation_history,
            search_context="",
            language_code=detected_language,
            prompt_type="off_topic",
            compassionate_mode=compassionate_mode,
            supports_crisis_card=request.supports_crisis_card,
        )
        response = await self.llm.chat(
            messages=messages,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            model_override=model_override,
        )
        message_id = str(uuid.uuid4())
        total_duration = time.time() - total_start
        logger.info(
            "Off-topic redirect completed",
            extra={"total_duration_seconds": f"{total_duration:.2f}"},
        )
        return ChatResponse(
            message_id=message_id,
            message=response.content + crisis_suffix,
            scripture_context=None,
            provider=response.provider,
            model=response.model,
            detected_translation=translation,
            translation_info=translation_info,
            crisis_resources=crisis_resources,
        )

    def _wants_clarification(
        self,
        detected_intent: str,
        is_verse_lookup: bool,
        compassionate: bool,
        history_len: int,
    ) -> bool:
        """BITB-078 gate: whether to ask one clarifying question instead of answering.

        Enforced here in code, not left to the classifier's judgement, per the
        story's non-negotiable exclusions: never for a verse lookup (unambiguous
        by construction), never when the safety pipeline flagged crisis support,
        and never past the first turn of a conversation -- by the second turn the
        prior exchange already supplies context, which also gives "at most one
        clarifying question per conversation" for free without tracking any
        extra state.
        """
        return (
            settings.chat_clarification_enabled
            and detected_intent == "NEEDS_CLARIFICATION"
            and not is_verse_lookup
            and not compassionate
            and history_len == 0
        )

    def _wants_follow_ups(self, compassionate: bool) -> bool:
        """BITB-080 gate: whether to ask the LLM for suggested follow-up questions.

        Enforced here in code rather than left to prompt wording alone, mirroring
        ``_wants_clarification``: never offered on a compassionate/crisis turn --
        someone in distress is not handed a menu of next questions. The other
        exclusions (off-topic, blocked, clarification, scripture-unavailable) never
        call this at all, since each of those early-return paths builds its own
        prompt without a ``follow_ups_enabled`` argument.
        """
        return settings.chat_follow_ups_enabled and not compassionate

    def _wants_cultural_tone(self, detected_intent: str, language_code: str) -> bool:
        """BITB-151 gate: whether to append the pastoral-register addendum.

        Enforced here in code rather than left to the classifier alone, mirroring
        ``_wants_follow_ups``/``_wants_clarification``: only a COMFORT/GUIDANCE
        turn, in a locale that actually has a registered note, with the flag on.
        A locale with no entry returns "" from ``get_pastoral_register_note``, so
        this is also where "no entry -> byte-identical to today" is guaranteed.
        """
        return (
            settings.chat_cultural_tone_enabled
            and detected_intent in PASTORAL_TONE_INTENTS
            and bool(get_pastoral_register_note(language_code))
        )

    def _cultural_tone_gate(self, detected_intent: str, language_code: str) -> bool:
        """Gate + metric emission in one call, shared by chat()/chat_stream() so
        wiring BITB-151 doesn't add a branch (and McCabe complexity) at either
        call site."""
        cultural_tone = self._wants_cultural_tone(detected_intent, language_code)
        if cultural_tone:
            chat_cultural_tone_applied_counter.add(
                1, {"language": language_code, "intent": detected_intent}
            )
        return cultural_tone

    def _filter_fabricated_follow_ups(
        self, candidates: list[str], cited_refs: set[str], compassionate: bool
    ) -> list[str]:
        """Drop any BITB-080 suggestion citing a verse reference this turn didn't cite.

        Shared by ``chat()`` and ``chat_stream()`` so the fabrication check (and the
        "2-3, or none" re-application once dropped suggestions leave fewer than 2) is
        written once. Suppressed entirely on a compassionate/crisis turn as a second,
        code-level guarantee alongside the prompt-level gate in ``_wants_follow_ups``.
        """
        if not candidates or compassionate:
            return []
        follow_ups = [
            s
            for s in candidates
            if all(str(ref) in cited_refs for ref in extract_all_references(s))
        ]
        return follow_ups if len(follow_ups) >= 2 else []

    @staticmethod
    def _history_content(msg: ConversationMessage, follow_ups_enabled: bool) -> str:
        """BITB-254: LLM-facing content of one history message.

        When follow-ups are on for this turn, an assistant message that had chips gets
        its FOLLOWUPS trailer re-attached (sanitized -- the echo is untrusted client
        input) so the model sees the format it is asked to keep writing, rather than
        imitating trailer-less history. Otherwise the content passes through unchanged.
        """
        if follow_ups_enabled and msg.role == "assistant" and msg.follow_ups:
            echoed = sanitize_follow_ups(msg.follow_ups)
            if echoed:
                return f"{msg.content}\n\n{format_follow_ups_trailer(echoed)}"
        return msg.content

    @staticmethod
    def _history_cited_refs(history: list[ConversationMessage]) -> set[str]:
        """BITB-254: verse refs in the history window ``_build_messages`` actually sends.

        A follow-up question in a longer conversation often points at a verse
        discussed a turn or two earlier; that is not a fabrication.
        """
        refs: set[str] = set()
        for msg in history[-settings.max_conversation_history :]:
            refs.update(str(ref) for ref in extract_all_references(msg.content))
        return refs

    @staticmethod
    def _record_follow_ups_outcome(
        *,
        enabled: bool,
        trailer_present: bool,
        candidates: list[str],
        follow_ups: list[str],
        language: str,
        history: list[ConversationMessage],
    ) -> None:
        """BITB-254: count a turn where follow-ups were enabled but none were sent."""
        if not enabled or follow_ups:
            return
        if candidates:
            reason = "fabrication_filter"
        elif trailer_present:
            reason = "too_few_valid"
        else:
            reason = "no_trailer"
        turns = len(history[-settings.max_conversation_history :])
        bucket = "0" if turns == 0 else "1-2" if turns <= 2 else "3-5" if turns <= 5 else "6+"
        chat_follow_ups_suppressed_counter.add(
            1, {"reason": reason, "language": language, "history_turns": bucket}
        )

    async def _handle_needs_clarification(
        self,
        request: ChatRequest,
        detected_language: str,
        translation: str,
        translation_info: dict | None,
        total_start: float,
        model_override: str | None = None,
        language_suggestion: str | None = None,
        crisis_resources: dict | None = None,
        crisis_suffix: str = "",
    ) -> "ChatResponse":
        """Ask one gentle clarifying question, skipping scripture search entirely."""
        logger.info("Message needs clarification, skipping scripture search")
        messages = self._build_messages(
            user_message=request.message,
            history=request.conversation_history,
            search_context="",
            language_code=detected_language,
            prompt_type="clarification",
        )
        response = await self.llm.chat(
            messages=messages,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            model_override=model_override,
        )
        chat_clarification_requested_counter.add(1, {"language": detected_language})
        message_id = str(uuid.uuid4())
        total_duration = time.time() - total_start
        logger.info(
            "Clarifying question completed",
            extra={"total_duration_seconds": f"{total_duration:.2f}"},
        )
        return ChatResponse(
            message_id=message_id,
            message=response.content + crisis_suffix,
            scripture_context=None,
            provider=response.provider,
            model=response.model,
            detected_translation=translation,
            translation_info=translation_info,
            language_suggestion=language_suggestion,
            crisis_resources=crisis_resources,
        )

    def _build_blocked_response(
        self,
        outcome: _SafetyOutcome,
        language: str,
        translation: str,
        translation_info: dict | None,
        crisis: dict | None = None,
        crisis_markdown: str = "",
        message_id: str | None = None,
    ) -> "ChatResponse":
        """Return a warm pre-written ChatResponse for blocked content (no LLM call)."""
        message = get_blocked_response(outcome.reason, language, crisis_markdown)
        logger.info(
            "Returning synthetic blocked-content response",
            extra={"reason": outcome.reason, "language": language},
        )
        return ChatResponse(
            message_id=message_id or str(uuid.uuid4()),
            message=message,
            scripture_context=None,
            provider="content_safety",
            model="content_safety",
            detected_translation=translation,
            translation_info=translation_info,
            crisis_resources=crisis,
        )

    async def _stream_blocked_response(
        self,
        outcome: _SafetyOutcome,
        message_id: str,
        language: str,
        translation: str,
        translation_info: dict | None,
        crisis_markdown: str = "",
    ) -> AsyncIterator[dict]:
        """Yield SSE-compatible chunks for a blocked-content synthetic response."""
        text = get_blocked_response(outcome.reason, language, crisis_markdown)
        logger.info(
            "Streaming synthetic blocked-content response",
            extra={"reason": outcome.reason, "language": language},
        )
        yield {
            "type": "metadata",
            "message_id": message_id,
            "scripture_context": None,
            "provider": "content_safety",
            "model": "content_safety",
            "detected_translation": translation,
            "translation_info": translation_info,
        }
        # Chunk by ~3-word segments to match real streaming cadence
        words = text.split(" ")
        chunk_size = 3
        for i in range(0, len(words), chunk_size):
            piece = " ".join(words[i : i + chunk_size])
            if i + chunk_size < len(words):
                piece += " "
            yield {"type": "content", "content": piece}
            await asyncio.sleep(0)  # cooperative yield, no real delay
        yield {"type": "completion", "verses_cited": []}

    @timed_stage("retrieval")
    async def _search_scripture(  # noqa: C901
        self,
        request: ChatRequest,
        translation: str,
        verse_refs: list,
        is_verse_lookup: bool,
        detected_language: str = "en",  # NEW
        model_override: str | None = None,  # NEW
        trace: RetrievalTrace | None = None,
    ) -> tuple[SearchResults | None, str]:
        """
        Search for relevant scripture, including direct lookups for specific verse references.

        Retries once on a transient DB disconnect via run_with_disconnect_retry
        (utils/db_retry.py) before degrading to a verse-less reply.

        Returns:
            Tuple of (scripture_context, search_context_prompt)
        """
        if not request.include_search:
            return None, ""

        search_start = time.time()

        try:
            scripture_context, extra_embeddings, boost_topics = await run_with_disconnect_retry(
                lambda: self._do_search_scripture(
                    request, translation, verse_refs, detected_language, model_override, trace
                ),
                op_name="Scripture search",
            )

            # BITB-178: surrounding verses for the referenced verse(s), prompt-only. Its own
            # fail-open guard: a failure here must never cost the user the answer.
            passage_context: list[dict] = []
            passage_carried_over = False
            if settings.passage_context_enabled:
                try:
                    passage_refs = verse_refs
                    if not passage_refs:
                        passage_refs = self._history_references(request.conversation_history)
                        passage_carried_over = bool(passage_refs)
                    if passage_refs:
                        passage_context = await self._fetch_passage_context(
                            passage_refs, translation, carried_over=passage_carried_over
                        )
                except Exception as e:
                    passage_context = []
                    passage_carried_over = False
                    scripture_pipeline_errors_counter.add(
                        1, {"stage": "passage_context", "error_type": type(e).__name__}
                    )
                    logger.warning(f"Passage context fetch failed: {type(e).__name__}: {e}")

            if trace is not None and passage_context:
                trace.passage_context_keys = keys_from_reference_strings(
                    [v["reference"] for entry in passage_context for v in entry["verses"]]
                )

            search_duration = time.time() - search_start
            logger.info(
                "Scripture search completed",
                extra={
                    "duration_seconds": f"{search_duration:.2f}",
                    "verses_found": len(scripture_context.verses) if scripture_context else 0,
                    "passages_found": (len(scripture_context.passages) if scripture_context else 0),
                    "passage_context_verses": sum(len(e["verses"]) for e in passage_context),
                    "passage_context_carried_over": passage_carried_over,
                    "is_verse_lookup": is_verse_lookup,
                    "query_expansion_used": extra_embeddings is not None,
                    "hybrid_search_used": settings.hybrid_search_enabled,
                    "topic_boosting_used": settings.topic_boosting_enabled and bool(boost_topics),
                    "boost_topics": boost_topics if boost_topics else [],
                },
            )
        except EmbeddingCircuitOpenError as e:
            # Embedding provider is known-down (breaker open) — degrade the same
            # way as any other search failure, but without the noisy stack trace
            # since this is an expected, already-logged condition.
            scripture_pipeline_errors_counter.add(
                1, {"stage": "search", "error_type": "EmbeddingCircuitOpenError"}
            )
            logger.warning(f"Scripture search skipped: embedding circuit breaker open: {e}")
            if trace is not None:
                trace.search_failed = True
                trace.retrieval_mode = "none"
            return None, ""
        except Exception as e:
            scripture_pipeline_errors_counter.add(
                1, {"stage": "search", "error_type": type(e).__name__}
            )
            logger.error(f"Scripture search failed: {type(e).__name__}: {e}", exc_info=True)
            if trace is not None:
                trace.search_failed = True
                trace.retrieval_mode = "none"
            return None, ""

        # Build context prompt from search results (plus BITB-178 surrounding passage, which
        # goes into the prompt only -- scripture_context is returned to clients unchanged).
        if scripture_context and (scripture_context.verses or scripture_context.passages):
            search_context_prompt = build_search_context_prompt(
                {
                    "verses": [v.model_dump() for v in scripture_context.verses],
                    "passages": [p.model_dump() for p in scripture_context.passages],
                },
                passage_context or None,
            )
        elif passage_context:
            search_context_prompt = build_search_context_prompt(
                {"verses": [], "passages": []}, passage_context
            )
        else:
            search_context_prompt = ""

        return scripture_context, search_context_prompt

    def _history_references(self, history: list[ConversationMessage]) -> list[VerseReference]:
        """Verse references to re-ground a follow-up that names none itself (BITB-178 FR2).

        Scans the last ``passage_context_history_lookback`` history messages: first the most
        recent user message containing a reference, then the most recent assistant message
        containing one. De-duplicated, order preserved. Returns [] when carry-over is disabled
        (lookback <= 0) or nothing is found.
        """
        lookback = settings.passage_context_history_lookback
        if lookback <= 0 or not history:
            return []
        recent = list(reversed(history[-lookback:]))

        def _latest(
            role: str, extract: Callable[[str], list[VerseReference]]
        ) -> list[VerseReference]:
            """References in the most recent ``role`` message that contains any."""
            for msg in recent:
                if msg.role == role:
                    found = extract(msg.content)
                    if found:
                        return found
            return []

        user_refs = _latest("user", lambda text: extract_references(text)[0])
        assistant_refs = _latest("assistant", extract_all_references)

        refs: list[VerseReference] = []
        seen: set[str] = set()
        for ref in [*user_refs, *assistant_refs]:
            if str(ref) not in seen:
                seen.add(str(ref))
                refs.append(ref)
        return refs

    async def _fetch_passage_context(
        self,
        refs: list[VerseReference],
        translation: str | None,
        carried_over: bool = False,
    ) -> list[dict]:
        """Fetch the verses around each reference for the prompt (BITB-178 FR1).

        For the first ``passage_context_max_references`` references, fetches
        ``passage_context_verses_before`` verses before and ``passage_context_verses_after``
        after (same chapter, same translation), clamped at verse 1. Returns the
        ``passage_context`` structure ``build_search_context_prompt`` renders; references whose
        range comes back empty are skipped. Errors propagate to the caller's fail-open guard.
        """
        before = settings.passage_context_verses_before
        after = settings.passage_context_verses_after
        # De-duplicate first, then cap the *attempts*: at most passage_context_max_references
        # range queries per turn, even when some of them come back empty.
        unique: dict[str, VerseReference] = {}
        for ref in refs:
            unique.setdefault(str(ref), ref)
        entries: list[dict] = []
        for ref in list(unique.values())[: max(0, settings.passage_context_max_references)]:
            end = ref.verse_end if ref.verse_end and ref.verse_end >= ref.verse_start else None
            focus_end = min(end or ref.verse_start, ref.verse_start + MAX_RANGE_SPAN - 1)
            verses = await self.search_service.get_verse_range(
                ref.book,
                ref.chapter,
                max(1, ref.verse_start - before),
                focus_end + after,
                translation,
            )
            if not verses:
                continue
            entries.append(
                {
                    "focus": str(ref),
                    "carried_over": carried_over,
                    "verses": [
                        {
                            "reference": v.reference,
                            "text": v.text,
                            "is_focus": v.chapter == ref.chapter
                            and ref.verse_start <= v.verse <= focus_end,
                        }
                        for v in verses
                    ],
                }
            )
        return entries

    async def _do_search_scripture(
        self,
        request: ChatRequest,
        translation: str,
        verse_refs: list,
        detected_language: str,
        model_override: str | None,
        trace: RetrievalTrace | None = None,
    ) -> tuple[SearchResults | None, list[list[float]] | None, list[str]]:
        """One attempt of the scripture search body, run under run_with_disconnect_retry.

        Returns (scripture_context, extra_embeddings, boost_topics) so the caller can
        log the same fields it always has without re-deriving them.
        """
        # Direct verse lookups for specific references
        direct_verses = await self._lookup_direct_verses(verse_refs, translation)

        # Embed the original query *concurrently* with query expansion (the two are
        # independent), so the original-query embedding is off the serial critical
        # path. The precomputed embedding is passed into the search call below so the
        # search service does not embed the same query a second time.
        extra_embeddings: list[list[float]] | None = None
        expansion_text: str | None = None
        if settings.query_expansion_enabled:
            query_embedding, (extra_embeddings, expansion_text) = await asyncio.gather(
                self._embed_query(request.message),
                self._build_expansion_embeddings(
                    request.message, detected_language, model_override, trace
                ),
            )
        else:
            query_embedding = await self._embed_query(request.message)

        # Topic detection for boosting (keyword-based, <10ms)
        boost_topics: list[str] = []
        if settings.topic_boosting_enabled:
            boost_topics = self._detect_topics(request.message, detected_language)

        boosted = settings.topic_boosting_enabled and bool(boost_topics)
        if trace is not None:
            trace.boost_topics = list(boost_topics)
            hybrid = settings.hybrid_search_enabled
            trace.retrieval_mode = (
                ("hybrid_boosted" if boosted else "hybrid")
                if hybrid
                else ("boosted" if boosted else "semantic")
            )

        # Semantic or hybrid search (optionally with topic boosting).
        # Query-expansion embeddings (when present) feed straight into the hybrid
        # search so expansion actually widens recall on the result we use — and the
        # HNSW candidate pool keeps it index-backed (no full-table scan).
        if settings.hybrid_search_enabled:
            if settings.topic_boosting_enabled and boost_topics:
                scripture_context = await self.search_service.search_hybrid_boosted(
                    query=request.message,
                    boost_topics=boost_topics,
                    max_verses=settings.max_context_verses,
                    max_passages=2,
                    similarity_threshold=0.35,
                    translation=translation,
                    semantic_weight=settings.hybrid_search_semantic_weight,
                    keyword_weight=settings.hybrid_search_keyword_weight,
                    topic_boost_factor=settings.topic_boost_factor,
                    extra_embeddings=extra_embeddings,
                    query_embedding=query_embedding,
                    language=detected_language,
                    keyword_terms=expansion_text,
                )
            else:
                scripture_context = await self.search_service.search_hybrid(
                    query=request.message,
                    max_verses=settings.max_context_verses,
                    max_passages=2,
                    similarity_threshold=0.35,
                    translation=translation,
                    semantic_weight=settings.hybrid_search_semantic_weight,
                    keyword_weight=settings.hybrid_search_keyword_weight,
                    extra_embeddings=extra_embeddings,
                    query_embedding=query_embedding,
                    language=detected_language,
                    keyword_terms=expansion_text,
                )
        else:
            if settings.topic_boosting_enabled and boost_topics:
                scripture_context = await self.search_service.search_boosted(
                    query=request.message,
                    boost_topics=boost_topics,
                    max_verses=settings.max_context_verses,
                    max_passages=2,
                    similarity_threshold=0.35,
                    translation=translation,
                    topic_boost_factor=settings.topic_boost_factor,
                    extra_embeddings=extra_embeddings,
                    query_embedding=query_embedding,
                )
            else:
                scripture_context = await self.search_service.search(
                    query=request.message,
                    max_verses=settings.max_context_verses,
                    max_passages=2,
                    similarity_threshold=0.35,
                    translation=translation,
                    extra_embeddings=extra_embeddings,
                    query_embedding=query_embedding,
                )

        # Merge direct lookup results with semantic search
        self._merge_direct_verses(scripture_context, direct_verses)

        return scripture_context, extra_embeddings, boost_topics

    async def _lookup_direct_verses(self, verse_refs: list, translation: str | None = None) -> list:
        """Look up specific verses from references, filtered by translation."""
        direct_verses = []
        for ref in verse_refs:
            if ref.verse_end:
                range_verses = await self.search_service.get_verse_range(
                    book=ref.book,
                    chapter=ref.chapter,
                    start_verse=ref.verse_start,
                    end_verse=ref.verse_end,
                    translation=translation,
                )
                direct_verses.extend(range_verses)
            else:
                verse = await self.search_service.get_verse(
                    book=ref.book,
                    chapter=ref.chapter,
                    verse=ref.verse_start,
                    translation=translation,
                )
                if verse:
                    direct_verses.append(verse)

        if direct_verses:
            logger.info("Direct verse lookup completed", extra={"verses_found": len(direct_verses)})
        return direct_verses

    async def _resolve_cited_verses(self, verse_refs: list, translation: str | None = None) -> list:
        """Resolve cited VerseReferences to full VerseResult objects.

        Unlike the semantic search pool (driven by the user's query), this returns
        exactly the verses the answer cited — expanding ranges to individual
        verses — so clients can merge them into their verse panel and the "Cited"
        tab is populated even for verses outside the pool. Dedupes by canonical
        reference and never raises: a DB miss or lookup error is skipped so the
        stream is never broken. Each per-reference lookup retries once on a
        transient DB disconnect via run_with_disconnect_retry (utils/db_retry.py)
        before being skipped.
        """
        resolved: dict[str, object] = {}
        for ref in verse_refs:
            try:
                if ref.verse_end and ref.verse_end > ref.verse_start:
                    # Cap pathological ranges (e.g. an LLM emitting "Psalm
                    # 119:1-176") so we never issue a huge fetch.
                    end = min(ref.verse_end, ref.verse_start + MAX_RANGE_SPAN - 1)

                    async def _fetch_range() -> list:
                        return await self.search_service.get_verse_range(
                            ref.book, ref.chapter, ref.verse_start, end, translation
                        )

                    range_verses = await run_with_disconnect_retry(
                        _fetch_range, op_name="Cited verse range resolution"
                    )
                    for verse in range_verses:
                        resolved.setdefault(verse.reference.lower(), verse)
                else:
                    # Single verse — also covers chapter-spanning ranges where the
                    # parser leaves verse_end < verse_start.
                    async def _fetch_single():
                        return await self.search_service.get_verse(
                            ref.book, ref.chapter, ref.verse_start, translation
                        )

                    verse = await run_with_disconnect_retry(
                        _fetch_single, op_name="Cited verse resolution"
                    )
                    if verse:
                        resolved.setdefault(verse.reference.lower(), verse)
            except Exception as e:
                scripture_pipeline_errors_counter.add(
                    1, {"stage": "resolve", "error_type": type(e).__name__}
                )
                logger.warning(f"Failed to resolve cited verse {ref}: {e}")
        return list(resolved.values())

    @timed_stage("grounding")
    async def _apply_verse_grounding(
        self,
        text: str,
        scripture_context: SearchResults | None,
        translation: str | None,
        language: str,
        resolved_verses: list | None = None,
        record_counts: bool = True,
    ) -> tuple[str, list]:
        """Rewrite fabricated/mismatched inline verse quotes to canonical DB text.

        A quote that is not the verse is kept, with the text added beside it.

        Returns (possibly-corrected text, list[Correction]). Reuses pre-resolved
        cited verses when the caller already has them (streaming path) to avoid a
        second DB pass; otherwise resolves the references it finds in ``text``.
        Never raises — grounding must never break a response.
        """
        if not settings.verse_grounding_enabled:
            return text, []
        start = time.perf_counter()
        try:
            if resolved_verses is None:
                resolved_verses = await self._resolve_cited_verses(
                    extract_all_references(text), translation
                )
            context_refs = {
                (v.book.lower(), v.chapter, v.verse)
                for v in (scripture_context.verses if scripture_context else [])
            }
            quotes_checked = count_checked_quotes(text, resolved_verses, language)
            corrected, corrections = ground_response(
                text,
                resolved_verses,
                context_refs,
                unresolved_behavior=settings.grounding_unresolved_behavior,
                language=language,
                paraphrase_mode=settings.grounding_paraphrases_mode,
            )
        except Exception as e:
            scripture_pipeline_errors_counter.add(
                1, {"stage": "grounding", "language": language, "error_type": type(e).__name__}
            )
            logger.warning(f"Verse grounding skipped due to error: {e}")
            return text, []

        duration_ms = (time.perf_counter() - start) * 1000
        # Detect-only corrections carry applied=False and leave the
        # text untouched, so they must not flip this histogram's corrected bit.
        attrs: dict[str, str | bool] = {
            "language": language,
            "corrected": any(c.applied for c in corrections),
        }
        verse_grounding_duration_histogram.record(duration_ms, attrs)
        if quotes_checked:
            verse_grounding_quotes_checked_counter.add(quotes_checked, {"language": language})
        if record_counts:
            schedule_loose_mismatches(
                language,
                [(c.reference.rsplit(" ", 1)[0], c.reason) for c in corrections if c.loose]
                + quote_outcomes(corrections),
            )
        for c in corrections:
            if c.loose:
                # BITB-502: log-only, counted apart from paraphrase detections.
                verse_grounding_loose_mismatches_counter.add(
                    1,
                    {
                        "language": language,
                        "reason": c.reason,
                        "book": c.reference.rsplit(" ", 1)[0],
                    },
                )
                logger.info(
                    LOOSE_MISMATCH_LOG_MESSAGE,
                    extra={
                        "reference": c.reference,
                        "reason": c.reason,
                        "original_quote": c.original_quote[:160],
                        "canonical_quote": (c.corrected_quote or "")[:160],
                        "language": language,
                    },
                )
                continue
            if c.reason == "paraphrased":
                # Measures BITB-053 Pass-2 detections: applied=False means
                # detect-only mode (text untouched — the measurement rollout,
                # see docs/HOW-TO-ROLLOUT-PARAPHRASE-GROUNDING.md); bracketed
                # tracks the nested-parens artifact — see monitoring.tf.
                verse_grounding_paraphrase_detections_counter.add(
                    1, {"language": language, "bracketed": c.bracketed, "applied": c.applied}
                )
            if not c.applied:
                # Detect-only: nothing was corrected, so keep it out of the
                # corrections counter and log at info, not warning.
                logger.info(
                    "Scripture paraphrase detected (not corrected)",
                    extra={
                        "reference": c.reference,
                        "reason": c.reason,
                        "original_quote": c.original_quote[:160],
                        "canonical_quote": (c.corrected_quote or "")[:160],
                        "language": language,
                    },
                )
                continue
            correction_attrs: dict[str, str | bool] = {
                "language": language,
                "reason": c.reason,
                "corrected": c.corrected_quote is not None,
                "book": c.reference.rsplit(" ", 1)[0],
            }
            verse_grounding_corrections_counter.add(1, correction_attrs)
            details = {
                "reference": c.reference,
                "reason": c.reason,
                "original_quote": c.original_quote[:160],
                "corrected_quote": (c.corrected_quote or "")[:160],
                "language": language,
            }
            # BITB-513: a kept prayer or saying is not a fidelity failure.
            log, message = (
                (logger.info, KEPT_QUOTE_LOG_MESSAGE)
                if c.reason == "unrelated"
                else (logger.warning, REPLACED_QUOTE_LOG_MESSAGE)
            )
            log(message, extra=details)
        return corrected, corrections

    @timed_stage("grounding")
    async def _ground_streamed_answer(
        self,
        cited_refs: list,
        full_response: str,
        scripture_context: SearchResults | None,
        translation: str | None,
        language: str,
        record_counts: bool = True,
    ) -> tuple[list, str, list]:
        """Resolve cited verses and ground the streamed answer as one timed stage.

        Returns ``(resolved_verses, corrected_message, corrections)``. The inner
        ``_apply_verse_grounding`` is also ``@timed_stage("grounding")``, but the
        re-entrancy guard means this outer frame owns the single "grounding"
        measurement (resolve + rewrite), matching the previous streaming behaviour.
        """
        resolved_verses = await self._resolve_cited_verses(cited_refs, translation)
        # Ground the streamed answer: detect fabricated/mismatched inline verse quotes
        # and rewrite them to canonical text. Reuses resolved_verses (no extra DB calls).
        # The tokens are already on the client's screen, so the correction is delivered
        # as an authoritative `corrected_message` the client swaps in — only when
        # something actually changed.
        corrected_message, corrections = await self._apply_verse_grounding(
            full_response,
            scripture_context,
            translation,
            language,
            resolved_verses=resolved_verses,
            record_counts=record_counts,
        )
        return resolved_verses, corrected_message, corrections

    def _merge_direct_verses(self, scripture_context: SearchResults, direct_verses: list) -> None:
        """Merge direct lookup verses into scripture context (at beginning)."""
        if not direct_verses or not scripture_context:
            return

        existing_refs = {(v.book, v.chapter, v.verse) for v in scripture_context.verses}
        for dv in direct_verses:
            if (dv.book, dv.chapter, dv.verse) not in existing_refs:
                scripture_context.verses.insert(0, dv)
                existing_refs.add((dv.book, dv.chapter, dv.verse))

    async def chat_stream(  # noqa: C901
        self, request: ChatRequest, *, client_country: str | None = None
    ) -> AsyncIterator[dict]:
        """
        Stream a chat response for real-time display.

        Yields:
            Dict with 'type' field:
            - {'type': 'metadata', 'message_id': '...', 'scripture_context': {...}, ...}
            - {'type': 'content', 'content': '...'}
        """
        # Generate unique message ID for feedback tracking
        message_id = str(uuid.uuid4())

        total_start = time.perf_counter()
        timings: dict[str, float] = {}
        stage_attrs = {"stream": True, "provider": settings.llm_provider}
        # Activate the per-request timing context read by @timed_stage-decorated methods.
        self._timings = timings
        self._stage_attrs = stage_attrs
        self._active_stages = set()

        # Resolve translation: user preference > language detection > default
        detected_language = detect_language(request.message)
        # Use the client-supplied language when present; fall back to auto-detection.
        effective_language = request.language if request.language else detected_language
        translation = resolve_translation(request.preferred_translation, effective_language)
        translation_info = get_translation_info(translation)
        model_override = get_model_override_for_language(effective_language)
        _confident_lang = detect_language_confident(request.message)
        language_suggestion = (
            _confident_lang
            if (request.language and _confident_lang and _confident_lang != request.language)
            else None
        )
        logger.info(
            "Language detection and translation resolution (stream)",
            extra={
                "detected_language": detected_language,
                "client_language": request.language,
                "effective_language": effective_language,
                "translation": translation,
                "user_preference": request.preferred_translation,
                "model_override": model_override,
                "message_chars": len(request.message),
            },
        )

        # Content safety check BEFORE LLM call (timed via @timed_stage on the method)
        safety = await self._check_content_safety(
            request.message,
            effective_language,
            request.session_id,
            context="chat stream",
            message_id=message_id,
        )
        # BITB-255: the hotline card is the FIRST event after the safety check -- before
        # intent detection, retrieval and the LLM -- so a later failure cannot lose it.
        crisis = self._crisis_payload(safety, request, effective_language, client_country)
        if crisis:
            yield {"type": "crisis_resources", "resources": crisis}
        if not safety.allowed:
            async for chunk in self._stream_blocked_response(
                safety,
                message_id,
                effective_language,
                translation,
                translation_info,
                crisis_markdown=self._crisis_fallback_markdown(crisis, effective_language, request),
            ):
                yield chunk
            return

        # Intent detection: short-circuit off-topic before scripture search
        detected_intent = "GENERAL"
        if settings.content_filter_intent_detection:
            detected_intent = await self._detect_intent(request.message, model_override)
            if detected_intent == "OFF_TOPIC":
                logger.info("Off-topic message detected in stream, skipping scripture search")

                # Send metadata first (no scripture context for off-topic)
                yield {
                    "type": "metadata",
                    "message_id": message_id,
                    "scripture_context": None,
                    "provider": settings.llm_provider,
                    "model": effective_llm_model(settings),
                    "detected_translation": translation,
                    "translation_info": translation_info,
                    "language_suggestion": language_suggestion,
                }

                messages = self._build_messages(
                    user_message=request.message,
                    history=request.conversation_history,
                    search_context="",
                    language_code=effective_language,
                    prompt_type="off_topic",
                    compassionate_mode=safety.compassionate,
                    supports_crisis_card=request.supports_crisis_card,
                )
                async for token in self.llm.chat_stream(
                    messages=messages,
                    temperature=settings.llm_temperature,
                    max_tokens=settings.llm_max_tokens,
                    model_override=model_override,
                ):
                    yield {"type": "content", "content": token}
                suffix = self._crisis_fallback_suffix(crisis, effective_language, request)
                if suffix:
                    yield {"type": "content", "content": suffix}
                yield {"type": "completion", "verses_cited": []}
                return

        # Check if this is a verse/prayer lookup request
        is_verse_lookup = is_verse_lookup_request(request.message)
        verse_refs, prayer_ref = extract_references(request.message)

        # BITB-078: a first-turn message too vague to answer gets one clarifying
        # question instead of a guessed full response, skipping scripture search.
        if self._wants_clarification(
            detected_intent,
            is_verse_lookup,
            safety.compassionate,
            len(request.conversation_history),
        ):
            logger.info("Message needs clarification in stream, skipping scripture search")
            yield {
                "type": "metadata",
                "message_id": message_id,
                "scripture_context": None,
                "provider": settings.llm_provider,
                "model": effective_llm_model(settings),
                "detected_translation": translation,
                "translation_info": translation_info,
                "language_suggestion": language_suggestion,
            }
            messages = self._build_messages(
                user_message=request.message,
                history=request.conversation_history,
                search_context="",
                language_code=effective_language,
                prompt_type="clarification",
            )
            async for token in self.llm.chat_stream(
                messages=messages,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                model_override=model_override,
            ):
                yield {"type": "content", "content": token}
            chat_clarification_requested_counter.add(1, {"language": effective_language})
            suffix = self._crisis_fallback_suffix(crisis, effective_language, request)
            if suffix:
                yield {"type": "content", "content": suffix}
            yield {"type": "completion", "verses_cited": []}
            return

        # Step 1: Search for relevant scripture (timed via @timed_stage)
        retrieval_trace = RetrievalTrace()
        scripture_context, search_context_prompt = await self._search_scripture(
            request,
            translation,
            verse_refs,
            is_verse_lookup,
            detected_language=effective_language,
            model_override=model_override,
            trace=retrieval_trace,
        )

        # Step 2: Send metadata before streaming starts
        yield {
            "type": "metadata",
            "message_id": message_id,
            "scripture_context": scripture_context.model_dump() if scripture_context else None,
            "provider": settings.llm_provider,
            "model": effective_llm_model(settings),
            "detected_translation": translation,
            "translation_info": translation_info,
            "language_suggestion": language_suggestion,
        }

        # Fail-closed grounding guard (BITB-058): if this scripture-seeking request
        # could not be grounded in any verse, stream an honest "try again" message
        # instead of an ungrounded LLM answer. Metadata was already sent above, so the
        # client renders this like any other assistant message.
        if self._scripture_grounding_unavailable(
            request, detected_intent, is_verse_lookup, scripture_context
        ):
            chat_scripture_unavailable_counter.add(1, {"language": effective_language})
            self._retrieval_miss_hook(
                request=request,
                ctx=scripture_context,
                trace=retrieval_trace,
                intent=detected_intent,
                is_verse_lookup=is_verse_lookup,
                language=effective_language,
                translation=translation,
                cited_refs=[],
                safety=safety,
                crisis=crisis,
            )
            logger.warning(
                "Scripture unavailable for a grounding-required stream; returning a "
                "fail-closed message instead of an ungrounded answer",
                extra={"intent": detected_intent, "language": effective_language},
            )
            record_stage(timings, "total", (time.perf_counter() - total_start) * 1000, stage_attrs)
            unavailable_msg = get_scripture_unavailable_response(
                effective_language
            ) + self._crisis_fallback_suffix(crisis, effective_language, request)
            yield {"type": "content", "content": unavailable_msg}
            yield {
                "type": "completion",
                "verses_cited": [],
                "resolved_verses": [],
                "scripture_unavailable": True,
            }
            return

        # Step 3: Build messages with appropriate prompt type
        prompt_type = self._determine_prompt_type(is_verse_lookup, prayer_ref)
        cultural_tone = self._cultural_tone_gate(detected_intent, effective_language)

        messages = self._build_messages(
            user_message=request.message,
            history=request.conversation_history,
            search_context=search_context_prompt,
            language_code=effective_language,
            prompt_type=prompt_type,
            compassionate_mode=safety.compassionate,
            supports_crisis_card=request.supports_crisis_card,
            follow_ups_enabled=self._wants_follow_ups(safety.compassionate),
            cultural_tone_enabled=cultural_tone,
            challenge_turn=self._is_challenge_turn(request),
        )

        # Step 4: Stream response content and accumulate full response
        full_response = ""
        first_token_at: float | None = None
        async for token in self.llm.chat_stream(
            messages=messages,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            model_override=model_override,
        ):
            if first_token_at is None:
                # TTFT = everything the user waits through before the first visible
                # token (safety + intent + retrieval + provider latency).
                first_token_at = time.perf_counter()
                record_stage(timings, "ttft", (first_token_at - total_start) * 1000, stage_attrs)
            full_response += token
            yield {"type": "content", "content": token}
        # BITB-255: clients without the crisis card get the verified numbers as a final
        # content chunk; `crisis_suffix` is re-appended to any corrected_message below.
        crisis_suffix = self._crisis_fallback_suffix(crisis, effective_language, request)
        if crisis_suffix:
            yield {"type": "content", "content": crisis_suffix}
        if first_token_at is not None:
            record_stage(
                timings, "generation", (time.perf_counter() - first_token_at) * 1000, stage_attrs
            )

        # BITB-320: post-generation processing (trailer strip, citation extraction, DB
        # grounding, follow-up filtering) is one unit shared with ``finalize``. A failure
        # here must NOT lose the reply's chips/verses: the text already reached the client,
        # so degrade to a best-effort completion instead of an error event.
        raw_streamed_response = full_response
        try:
            completion, _ = await self._build_completion(
                raw_streamed_response,
                request_history=request.conversation_history,
                scripture_context=scripture_context,
                translation=translation,
                language=effective_language,
                compassionate=safety.compassionate,
                crisis_suffix=crisis_suffix,
                include_search=request.include_search,
                on_grounded=lambda refs: self._retrieval_miss_hook(
                    request=request,
                    ctx=scripture_context,
                    trace=retrieval_trace,
                    intent=detected_intent,
                    is_verse_lookup=is_verse_lookup,
                    language=effective_language,
                    translation=translation,
                    cited_refs=refs,
                    safety=safety,
                    crisis=crisis,
                ),
            )
        except Exception:
            logger.exception("Chat stream post-generation failed; sending degraded completion")
            completion = self._degraded_completion(
                raw_streamed_response,
                request_history=request.conversation_history,
                compassionate=safety.compassionate,
                crisis_suffix=crisis_suffix,
            )

        record_stage(timings, "total", (time.perf_counter() - total_start) * 1000, stage_attrs)
        logger.info(
            "chat_stage_timings %s",
            format_timings(timings),
            extra={"timings_ms": timings, "stream": True},
        )

        yield completion

    async def _build_completion(
        self,
        raw_text: str,
        *,
        request_history: list[ConversationMessage],
        scripture_context: SearchResults | None,
        translation: str,
        language: str,
        compassionate: bool,
        crisis_suffix: str = "",
        include_search: bool = False,
        on_grounded: Callable[[list], None] | None = None,
        record_metrics: bool = True,
    ) -> tuple[dict, bool]:
        """Build the ``completion`` payload for a finished reply (shared, BITB-320).

        ``raw_text`` is the reply exactly as streamed (FOLLOWUPS trailer included).
        Returns ``(payload, trailer_present)``. ``on_grounded`` receives the merged
        VerseReference list once resolved (retrieval-miss diagnostics hook).
        ``record_metrics=False`` (used by ``finalize``) skips the per-turn follow-up
        counter, extraction log and structured-output stats so a recovery never
        double-counts a turn already recorded by the stream.
        """
        # BITB-080: strip the "<!-- FOLLOWUPS: ... -->" trailer (if any) before any
        # downstream consumer sees it -- citation extraction, grounding, and the
        # verse-fabrication filter below must all work against the clean body, never
        # the raw streamed text. `trailer_stripped` tracks whether the client's
        # already-streamed text needs to be replaced.
        full_response, follow_up_candidates = split_follow_ups(raw_text)
        trailer_stripped = full_response != raw_text

        # Extract cited verses (dual-source).
        structured = parse_structured_citations(full_response)
        regex_extracted = extract_all_references(full_response)

        # Merge and deduplicate (structured takes priority, regex catches misses).
        # Keep the VerseReference objects (not just their string form) so we can
        # resolve them against the DB below -- including verses the LLM cited that
        # are NOT in the semantic search pool.
        merged_refs: dict[str, object] = {}
        for v in structured:
            merged_refs.setdefault(str(v), v)
        for v in regex_extracted:
            merged_refs.setdefault(str(v), v)

        verses_cited = list(merged_refs.keys())

        # Resolve the cited references to full VerseResult objects so the client
        # can merge them into its verse panel (see completion fields below).
        resolved_verses, corrected_message, corrections = await self._ground_streamed_answer(
            list(merged_refs.values()),
            full_response,
            scripture_context,
            translation,
            language,
            record_counts=record_metrics,
        )

        # AC2 (BITB-055): emit a business-level SLI when scripture search was
        # attempted but produced zero DB context AND zero resolved citations --
        # the exact signature of a silent pipeline failure. Off-topic early-returns
        # (include_search=False) are excluded; those are expected to be verse-less.
        if (
            include_search
            and not (scripture_context and scripture_context.verses)
            and not resolved_verses
        ):
            chat_verseless_responses_counter.add(1, {"language": language})

        # BITB-256: weak/failed retrieval diagnostics (fire-and-forget, never raises).
        if on_grounded is not None:
            on_grounded(list(merged_refs.values()))

        # Track LLM structured output compliance -- helps decide whether to
        # invest in tool/function calling as a more reliable mechanism.
        has_structured = len(structured) > 0
        has_regex = len(regex_extracted) > 0
        if record_metrics:
            logger.info(
                "Verse extraction completed",
                extra={
                    "structured_count": len(structured),
                    "regex_count": len(regex_extracted),
                    "total_unique": len(verses_cited),
                    "cited_resolved": len(resolved_verses),
                    "llm_structured_present": has_structured,
                    "regex_only": has_regex and not has_structured,
                },
            )

        # Two distinct fields, intentionally:
        #   verses_cited   - list[str] of raw citation references (range form
        #                    preserved, e.g. "Romans 8:38-39"; may include refs
        #                    not in the DB). Drives the client's intersection
        #                    "Cited" filter and feedback logging.
        #   resolved_verses - list[VerseResult] of the SAME citations resolved
        #                    against the DB (ranges expanded to individual
        #                    verses, with text + localized_book). The client
        #                    merges these into its verse pool so the filter has
        #                    cards to match even for verses outside the semantic
        #                    search results.
        completion: dict = {
            "type": "completion",
            "verses_cited": verses_cited,
            "resolved_verses": [v.model_dump() for v in resolved_verses],
        }
        # Sent whenever the authoritative body differs from what the client already
        # rendered token-by-token -- either grounding rewrote a quote (BITB-053), or
        # a FOLLOWUPS trailer (BITB-080) was stripped from it. `corrections` keeps
        # its own narrower meaning (only present when a quote was actually rewritten).
        # Detect-only entries (applied=False) changed nothing and are never sent.
        rewrites = [c for c in corrections if c.applied]
        if rewrites or trailer_stripped:
            completion["corrected_message"] = corrected_message + crisis_suffix
        if rewrites:
            completion["corrections"] = [
                {"reference": c.reference, "reason": c.reason} for c in rewrites
            ]

        # citations (BITB-086): where each verses_cited reference sits in the text the
        # client actually renders (post-correction), never pre-correction content.
        completion["citations"] = [
            asdict(span) for span in extract_citation_spans(corrected_message + crisis_suffix)
        ]

        # BITB-080: never offer a suggestion that cites a verse reference outside
        # what was actually cited in this answer (verses_cited, the final
        # post-grounding set) -- a fabricated reference in a suggestion is exactly
        # as unacceptable as one in the answer body itself.
        follow_ups = self._filter_fabricated_follow_ups(
            follow_up_candidates,
            set(verses_cited) | self._history_cited_refs(request_history),
            compassionate,
        )
        if record_metrics:
            self._record_follow_ups_outcome(
                enabled=self._wants_follow_ups(compassionate),
                trailer_present=trailer_stripped,
                candidates=follow_up_candidates,
                follow_ups=follow_ups,
                language=language,
                history=request_history,
            )
        if follow_ups:
            completion["follow_ups"] = follow_ups
        return completion, trailer_stripped

    def _degraded_completion(
        self,
        raw_text: str,
        *,
        request_history: list[ConversationMessage],
        compassionate: bool,
        crisis_suffix: str = "",
    ) -> dict:
        """Best-effort ``completion`` when ``_build_completion`` raised (BITB-320).

        Each part is computed in its own ``try`` so one failure cannot lose the others.
        No DB access: ``resolved_verses`` is empty (clients still linkify ``verses_cited``).
        """
        clean = raw_text
        follow_up_candidates: list[str] = []
        try:
            clean, follow_up_candidates = split_follow_ups(raw_text)
        except Exception:  # noqa: BLE001
            logger.exception("Degraded completion: trailer split failed")
        completion: dict = {
            "type": "completion",
            "verses_cited": [],
            "resolved_verses": [],
            "citations": [],
            "degraded": True,
        }
        try:
            completion["verses_cited"] = list(
                dict.fromkeys(str(r) for r in extract_all_references(clean))
            )
        except Exception:  # noqa: BLE001
            logger.exception("Degraded completion: reference extraction failed")
        try:
            completion["citations"] = [
                asdict(span) for span in extract_citation_spans(clean + crisis_suffix)
            ]
        except Exception:  # noqa: BLE001
            logger.exception("Degraded completion: citation spans failed")
        try:
            follow_ups = self._filter_fabricated_follow_ups(
                follow_up_candidates,
                set(completion["verses_cited"]) | self._history_cited_refs(request_history),
                compassionate,
            )
            if follow_ups:
                completion["follow_ups"] = follow_ups
        except Exception:  # noqa: BLE001
            logger.exception("Degraded completion: follow-up filter failed")
        if clean != raw_text:
            completion["corrected_message"] = clean + crisis_suffix
        return completion

    async def finalize(
        self, req: FinalizeRequest, may_call_llm: Callable[[], Awaitable[bool]] | None = None
    ) -> dict:
        """BITB-320: rebuild the ``completion`` fields for text a client already received.

        Never raises: anything that cannot be computed is omitted (the route returns 200).
        Verses are always resolved from the DB in the user's translation; client text is
        never echoed back as scripture. Never logs message or assistant text.

        ``may_call_llm`` is awaited only when chips need an LLM call; False means no chips.
        """
        language = req.language if req.language else detect_language(req.message)
        translation = resolve_translation(req.preferred_translation, language)
        text = req.assistant_text
        # A stream cut inside the trailer leaves an unterminated "<!-- FOLLOWUPS: ..." tail;
        # drop it so it can never be shown. (A complete trailer is handled by split_follow_ups.)
        stripped_tail = _UNTERMINATED_TRAILER.sub("", text)
        truncated = _looks_truncated(text)
        outcome = "ok"
        try:
            completion, trailer_present = await self._build_completion(
                stripped_tail,
                request_history=req.conversation_history,
                scripture_context=None,
                translation=translation,
                language=language,
                compassionate=False,
                record_metrics=False,
            )
        except Exception:
            logger.exception("Chat finalize: completion build failed; degrading")
            outcome = "error"
            completion = self._degraded_completion(
                stripped_tail, request_history=req.conversation_history, compassionate=False
            )
            trailer_present = True
        completion.pop("type", None)
        completion.pop("degraded", None)

        if outcome != "error" and not completion.get("follow_ups"):
            outcome = "no_chips"
            if (
                not trailer_present
                and settings.chat_follow_ups_enabled
                and await self._may_generate_chips(may_call_llm)
            ):
                chips, failed = await self._llm_follow_ups(
                    req, language, stripped_tail, set(completion["verses_cited"])
                )
                if chips:
                    completion["follow_ups"] = chips
                    outcome = "llm_chips"
                elif failed:
                    outcome = "error"

        if stripped_tail != text and "corrected_message" not in completion:
            completion["corrected_message"] = split_follow_ups(stripped_tail)[0]
        completion["truncated"] = truncated
        chat_finalize_counter.add(
            1, {"reason": req.reason, "platform": req.platform, "outcome": outcome}
        )
        logger.warning(
            "Chat finalize requested",
            extra={
                "reason": req.reason,
                "platform": req.platform,
                "outcome": outcome,
                "truncated": truncated,
                "language": language,
                "assistant_chars": len(text),
                "message_id": req.message_id,
            },
        )
        return completion

    async def _may_generate_chips(self, may_call_llm: Callable[[], Awaitable[bool]] | None) -> bool:
        """Ask ``may_call_llm`` without holding a database connection (BITB-482).

        The verse lookups leave this request's connection checked out, and the check takes one
        of its own. Holding both would let concurrent requests use up the pool while each waits
        for its second connection. An error here costs the chips, not the verses.
        """
        if may_call_llm is None:
            return True
        try:
            # Reads only so far. Unlike commit, rollback also works after a failed query.
            await self.db_session.rollback()
            return await may_call_llm()
        except Exception:  # noqa: BLE001
            logger.exception("Chat finalize: paid-call check failed; skipping chips")
            return False

    async def _llm_follow_ups(
        self, req: FinalizeRequest, language: str, clean_text: str, cited: set[str]
    ) -> tuple[list[str], bool]:
        """One bounded LLM call for chips when the reply has no trailer (BITB-320).

        Returns ``(chips, failed)``. Skipped on a compassionate/crisis turn (the safety
        pipeline is re-run on the user's message; any failure there also means no chips).
        """
        try:
            safety = await self._check_content_safety(
                req.message,
                language,
                req.session_id,
                context="chat finalize",
                record_sample=False,
            )
            if not safety.allowed or safety.compassionate:
                return [], False
            body = split_follow_ups(clean_text)[0]
            messages = [
                ChatMessage(role="system", content=get_follow_ups_only_prompt(language)),
                ChatMessage(
                    role="user",
                    content=f"User message:\n{req.message}\n\nAssistant answer:\n{body}",
                ),
            ]
            response = await self.llm.chat(
                messages=messages,
                temperature=0.3,
                max_tokens=200,
                model_override=get_model_override_for_language(language),
            )
            _, candidates = split_follow_ups(response.content)
            chips = self._filter_fabricated_follow_ups(
                candidates, cited | self._history_cited_refs(req.conversation_history), False
            )
            return chips, False
        except Exception as exc:  # noqa: BLE001 - an LLM failure means no chips, never a 5xx
            logger.warning("Chat finalize: follow-up LLM call failed: %s", type(exc).__name__)
            return [], True

    @staticmethod
    def _with_challenge_note(user_message: str, language_code: str, challenge_turn: bool) -> str:
        """BITB-401: the final user message, plus the challenge-turn note when it applies."""
        if not challenge_turn:
            return user_message
        return user_message + get_challenge_turn_note(language_code)

    @staticmethod
    def _is_challenge_turn(request: ChatRequest) -> bool:
        """BITB-401: True when the user is questioning a previous assistant answer."""
        if not settings.challenge_turn_guidance_enabled:
            return False
        recent = request.conversation_history[-settings.max_conversation_history :]
        if not any(m.role == "assistant" for m in recent):
            return False
        return is_challenge_message(request.message)

    def _determine_prompt_type(self, is_verse_lookup: bool, prayer_ref) -> str:
        """Determine the appropriate prompt type based on request characteristics."""
        if is_verse_lookup and prayer_ref:
            return "prayer_lookup"
        elif is_verse_lookup:
            return "verse_lookup"
        return "default"

    def _build_messages(
        self,
        user_message: str,
        history: list[ConversationMessage],
        search_context: str = "",
        language_code: str = "en",
        prompt_type: str = "default",
        compassionate_mode: bool = False,
        follow_ups_enabled: bool = False,
        cultural_tone_enabled: bool = False,
        supports_crisis_card: bool = True,
        challenge_turn: bool = False,
    ) -> list[ChatMessage]:
        """
        Build the message list for the LLM.

        Args:
            user_message: Current user message
            history: Previous conversation messages
            search_context: Optional scripture context from search
            language_code: Detected language code for response language
            prompt_type: Type of prompt ("default", "verse_lookup", "prayer_lookup", "off_topic",
                "clarification")
            compassionate_mode: When True, appends the compassionate addendum to the system prompt
            supports_crisis_card: Selects the addendum variant (card shown above vs. verified
                numbers appended below the reply for clients without the card)
            follow_ups_enabled: When True, appends FOLLOW_UP_SUGGESTIONS_GUIDANCE (BITB-080) so the
                model appends a "<!-- FOLLOWUPS: ... -->" trailer. Callers for off_topic and
                clarification prompt types must never pass True (see _wants_follow_ups).
            cultural_tone_enabled: When True and prompt_type is "default", appends the BITB-151
                pastoral-register note for language_code (a no-op if the locale has none). Callers
                for off_topic/clarification/verse_lookup/prayer_lookup must never pass True (see
                _wants_cultural_tone) -- enforced again below as defense in depth.
            challenge_turn: When True (BITB-401), the final user message gets the challenge-turn
                note appended. Prompt only: never stored, echoed or added to scripture_context.

        Returns:
            List of ChatMessage objects for the LLM
        """
        logger.debug(
            "Building messages for LLM",
            extra={
                "language_code": language_code,
                "prompt_type": prompt_type,
                "has_search_context": bool(search_context),
                "compassionate_mode": compassionate_mode,
                "follow_ups_enabled": follow_ups_enabled,
                "cultural_tone_enabled": cultural_tone_enabled,
                "challenge_turn": challenge_turn,
            },
        )

        messages = []

        # Select appropriate system prompt based on request type
        if prompt_type == "off_topic":
            system_prompt = get_system_prompt(language_code) + "\n\n" + OFF_TOPIC_PROMPT
        elif prompt_type == "clarification":
            system_prompt = get_system_prompt(language_code) + "\n\n" + CLARIFICATION_PROMPT
        elif prompt_type == "verse_lookup":
            system_prompt = get_verse_lookup_prompt(language_code)
        elif prompt_type == "prayer_lookup":
            system_prompt = get_prayer_lookup_prompt(language_code)
        else:
            system_prompt = get_system_prompt(language_code)

        # BITB-151: pastoral-register addendum, informational prompt types only
        # excluded -- prompt_type comes from _determine_prompt_type (a regex on
        # the message) which is independent of the detected intent, so a
        # COMFORT-classified message could still arrive here as "verse_lookup".
        if cultural_tone_enabled and prompt_type == "default":
            system_prompt = system_prompt + get_pastoral_register_note(language_code)

        if compassionate_mode:
            system_prompt = system_prompt + get_compassionate_addendum(supports_crisis_card)

        if follow_ups_enabled:
            system_prompt = system_prompt + FOLLOW_UP_SUGGESTIONS_GUIDANCE

        system_content = system_prompt
        if search_context:
            system_content = search_context + "\n" + system_prompt

        messages.append(ChatMessage(role="system", content=system_content))

        # Add conversation history (limited to max)
        recent_history = history[-settings.max_conversation_history :]
        for msg in recent_history:
            content = self._history_content(msg, follow_ups_enabled)
            messages.append(ChatMessage(role=msg.role, content=content))

        # Add current user message
        messages.append(
            ChatMessage(
                role="user",
                content=self._with_challenge_note(user_message, language_code, challenge_turn),
            )
        )

        return messages

    async def get_verse_context(self, book: str, chapter: int, verse: int) -> dict:
        """
        Get a verse with surrounding context.

        Useful when user clicks on a verse to learn more.
        """
        verses = await self.search_service.get_context(
            book=book, chapter=chapter, verse=verse, context_size=3
        )

        return {"target_verse": verse, "verses": [v.model_dump() for v in verses]}
