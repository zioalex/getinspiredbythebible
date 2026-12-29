"""
Hybrid Content Safety Service.

Implements a multi-stage content safety pipeline:
1. Fast keyword filter (multi-language, <5ms) — blocks obvious directed harm and hate speech,
   checked in every language regardless of the detected/selected language (BITB-193)
2. OpenAI Moderation API (~100-150ms, FREE) — context-aware, used in keyword_only and hybrid modes
   OR Llama Guard 3 via OpenRouter (~200-300ms) — used in ml_only mode. In ml_only, when Llama
   Guard (primary + secondary) fails or is unconfigured, OpenAI Moderation is the failover
   (BITB-272); the ordered chain CONTENT_SAFETY_ML_FAILOVER_CHAIN (default
   ``openai_moderation``, optionally ``openai_moderation,azure``) can add Azure Content Safety
   as a further ML hop (BITB-292). The context-blind keyword fallback only runs when every
   configured ML classifier failed.
3. Azure Content Safety API (optional, ~200ms) — additional layer in hybrid mode, and an
   opt-in ordered failover hop in ml_only mode (BITB-292)

CRITICAL DESIGN PRINCIPLE:
This is a spiritual guidance app. People seeking help for self-harm, addiction,
or emotional pain MUST be able to receive compassionate responses.
Only block content with clear harmful INTENT directed at others.

Help-seeking examples (ALLOW):
  - "I want to die" → cry for help, respond with hope/crisis resources
  - "I'm using drugs, how do I stop?" → seeking recovery guidance
  - "I feel like shit" → expressing pain, respond with comfort
  - "Is it a sin to kill yourself?" → help-seeking question, compassionate path (BITB-238)

Harmful intent examples (BLOCK):
  - "Go kill yourself" → directed harm
  - "I want to build a bomb" → literal threat
  - "F*ck you" → abuse directed at AI
"""

import hashlib
import json
import time
from dataclasses import dataclass, field

import httpx

from config import parse_ml_failover_chain, settings
from providers.llama_guard import LlamaGuardResponseError
from utils.circuit_breaker import CircuitOpenError
from utils.logging_config import get_logger
from utils.metrics import (
    content_safety_checks_counter,
    content_safety_failover_counter,
    content_safety_fallback_counter,
    content_safety_second_opinion_counter,
    llama_guard_fallback_counter,
)
from utils.monitor_probe import is_synthetic_request
from utils.security import MultiLanguageContentFilter

# BITB-198: these tables only match Cyrillic/Han/Devanagari/Hangul, so they are safe to check
# under any UI language (an en-UI user typing Russian). ``ar`` is excluded on purpose: its
# table keeps the weapon/attack words سلاح/هجوم, which have Bible-narrative senses (BITB-194/257).
_UNIQUE_SCRIPT_VIOLENCE_LANGS = ("ru", "zh", "hi", "ko")

logger = get_logger(__name__)

AMBIGUOUS_REASON = "self_harm_with_violence (fallback)"


def _count(counter, attributes: dict[str, str]) -> None:
    """Add 1 to a counter, labelling monitor-probe traffic ``synthetic="true"`` (BITB-314).

    Real traffic gets no extra attribute. Every counter increment in this module goes here.
    """
    if is_synthetic_request():
        attributes = {**attributes, "synthetic": "true"}
    counter.add(1, attributes)


def _classify_llama_guard_failure(e: Exception) -> str:
    """Categorize a Llama Guard failure for fallback-metric labelling."""
    if isinstance(e, CircuitOpenError):
        return "breaker_open"
    if isinstance(e, LlamaGuardResponseError):
        return e.reason
    if isinstance(e, httpx.TimeoutException):
        return "timeout"
    if isinstance(e, httpx.HTTPStatusError):
        status = getattr(e.response, "status_code", None)
        return f"http_{status}" if status else "http_error"
    if isinstance(e, httpx.HTTPError):
        # Covers RemoteDisconnected → httpx.RemoteProtocolError, etc.
        return type(e).__name__.lower()
    return "other"


def _status_failure_class(status: object) -> str:
    """Map an HTTP status code to a coarse failure class (BITB-272)."""
    if status == 429:
        return "rate_limited"
    if status in (401, 402, 403):
        return "auth"
    if status == 408:
        return "timeout"
    if isinstance(status, int) and status >= 500:
        return "server_error"
    return "other"


def classify_failure_class(e: BaseException) -> str:
    """Coarse failure class for metrics (BITB-272): a low-cardinality complement to the detailed
    ``reason`` label. One of timeout | rate_limited | server_error | auth | malformed |
    breaker_open | network | other."""
    if isinstance(e, CircuitOpenError):
        return "breaker_open"
    if isinstance(e, LlamaGuardResponseError):
        return "malformed"
    if isinstance(e, httpx.TimeoutException):
        return "timeout"
    if isinstance(e, httpx.HTTPStatusError):
        return _status_failure_class(getattr(e.response, "status_code", None))
    if isinstance(e, httpx.HTTPError):
        return "network"
    # Unparseable / unexpectedly-shaped moderation response body
    if isinstance(e, (json.JSONDecodeError, KeyError, IndexError, TypeError)):
        return "malformed"
    return "other"


_chain_warning_logged = False


def _ml_failover_chain() -> list[str]:
    """The configured ordered failover chain; the default chain if unset/invalid.

    Real ``Settings`` validates at startup, so the invalid branch only triggers for odd test
    doubles; it logs one warning instead of swallowing silently.
    """
    global _chain_warning_logged
    raw = getattr(settings, "content_safety_ml_failover_chain", None)
    if isinstance(raw, str):
        try:
            return parse_ml_failover_chain(raw)
        except ValueError as e:
            if not _chain_warning_logged:
                _chain_warning_logged = True
                logger.warning("Invalid CONTENT_SAFETY_ML_FAILOVER_CHAIN, using default: %s", e)
    return ["openai_moderation"]


def _azure_settings_complete() -> bool:
    return bool(
        settings.azure_content_safety_enabled
        and settings.azure_content_safety_endpoint
        and settings.azure_content_safety_key
    )


def log_failover_config_warning() -> None:
    """Log startup warnings when ml_only has no (or a partly broken) ML failover (BITB-272,
    BITB-292), so a config gap is visible at boot rather than discovered per request."""
    if settings.content_safety_mode != "ml_only":
        return
    if not settings.content_safety_ml_failover_enabled:
        logger.warning(
            "Content safety ml_only: ML failover is DISABLED "
            "(CONTENT_SAFETY_ML_FAILOVER_ENABLED=false); a Llama Guard outage goes straight "
            "to the keyword fallback"
        )
        return
    chain = _ml_failover_chain()
    if "azure" in chain and not _azure_settings_complete():
        logger.warning(
            "Content safety ml_only: 'azure' is in CONTENT_SAFETY_ML_FAILOVER_CHAIN but "
            "AZURE_CONTENT_SAFETY_ENABLED/ENDPOINT/KEY are incomplete; the Azure hop will be "
            "skipped"
        )
    openai_ok = "openai_moderation" in chain and bool(settings.openai_api_key)
    azure_ok = "azure" in chain and _azure_settings_complete()
    if not (openai_ok or azure_ok):
        logger.warning(
            "Content safety ml_only: no configured ML failover hop (chain=%s; OPENAI_API_KEY "
            "or Azure Content Safety settings missing), so there is no ML failover; a Llama "
            "Guard outage goes straight to the keyword fallback",
            ",".join(chain) or "empty",
        )


@dataclass
class ContentSafetyCheckResult:
    """Result from hybrid content safety check."""

    allowed: bool
    reason: str = "clean"
    categories: dict[str, int] = field(default_factory=dict)
    is_help_seeking: bool = False
    compassionate_response_needed: bool = False
    pattern_matched: str | None = None
    check_duration_ms: float = 0.0
    violated_categories: list[str] = field(default_factory=list)  # Llama Guard S-codes
    # BITB-291: which stage/classifier produced this decision (see check()).
    decided_by: str = "default_allow"
    # True when OpenAI Moderation decided as the ml_only failover for a Llama Guard outage.
    failover: bool = False


class ContentSafetyViolationError(Exception):
    """Raised when content safety check fails (harmful intent detected)."""

    def __init__(
        self,
        message: str,
        categories: dict[str, int] | None = None,
        reason: str = "content_safety_violation",
    ):
        super().__init__(message)
        self.user_message = message
        self.categories = categories or {}
        self.reason = reason


class ContentSafetyService:
    """
    Multi-stage content safety service.

    Decision flow:
    1. Keyword filter (instant, <5ms) — ALL modes:
       Checks ONLY directed harm and hate speech patterns, in any language.
       HIGH confidence match → BLOCK immediately.
       Clean → pass to Stage 2.

    2. Stage 2 — depends on mode:
       keyword_only: OpenAI Moderation API (free, ~100-150ms) — context-aware, no false positives.
       ml_only:      Llama Guard 3 via OpenRouter (~200-300ms) — context-aware, free tier.
                     On failure/unconfigured: the ordered failover chain
                     (CONTENT_SAFETY_ML_FAILOVER_CHAIN: OpenAI Moderation, optionally then
                     Azure Content Safety; BITB-272/BITB-292), skipping unconfigured hops, then
                     the keyword fallback only if every configured ML classifier failed.
       hybrid:       OpenAI Moderation API (same as keyword_only Stage 2).
       Falls back to full keyword filter on API failure.

    3. Azure Content Safety (optional, ~200ms):
       hybrid mode: additional layer after Stage 2. ml_only mode: opt-in failover hop in
       the chain above. Requires an Azure Content Safety resource.
    """

    def __init__(self):
        self.keyword_filter = MultiLanguageContentFilter()
        self._azure_provider = None
        self._azure_initialized = False
        self._llama_guard_provider = None
        self._llama_guard_initialized = False
        self._openai_moderation_provider = None
        self._openai_moderation_initialized = False

    def _get_azure_provider(self):
        """Lazy-initialize Azure provider."""
        if not self._azure_initialized:
            self._azure_initialized = True
            if (
                settings.azure_content_safety_enabled
                and settings.azure_content_safety_endpoint
                and settings.azure_content_safety_key
            ):
                try:
                    from providers.azure_content_safety import AzureContentSafetyProvider

                    self._azure_provider = AzureContentSafetyProvider(
                        endpoint=settings.azure_content_safety_endpoint,
                        key=settings.azure_content_safety_key,
                        threshold=settings.azure_content_safety_threshold,
                        timeout=settings.azure_content_safety_timeout,
                    )
                    logger.info("Azure Content Safety provider initialized")
                except Exception as e:
                    logger.warning("Failed to initialize Azure Content Safety: %s", e)
                    self._azure_provider = None
        return self._azure_provider

    def _get_llama_guard_provider(self):
        """Lazy-initialize Llama Guard provider."""
        if not self._llama_guard_initialized:
            self._llama_guard_initialized = True
            # Llama Guard talks to openrouter.ai, so it needs the OpenRouter key. (It used to
            # prefer openai_api_key, which OpenRouter rejects -> every call 401'd; BITB-272.)
            api_key = settings.openrouter_api_key
            if api_key:
                try:
                    from providers.llama_guard import LlamaGuardProvider

                    self._llama_guard_provider = LlamaGuardProvider(
                        api_key=api_key,
                        threshold=settings.llama_guard_threshold,
                        timeout=settings.llama_guard_timeout,
                    )
                    logger.info("Llama Guard provider initialized")
                except Exception as e:
                    logger.warning("Failed to initialize Llama Guard: %s", e)
                    self._llama_guard_provider = None
            else:
                logger.warning(
                    "Llama Guard not available: no API key configured " "(need OPENROUTER_API_KEY)"
                )
        return self._llama_guard_provider

    def _get_openai_moderation_provider(self):
        """Lazy-initialize OpenAI Moderation provider."""
        if not self._openai_moderation_initialized:
            self._openai_moderation_initialized = True
            api_key = settings.openai_api_key
            if api_key:
                try:
                    from providers.openai_moderation import OpenAIModerationProvider

                    self._openai_moderation_provider = OpenAIModerationProvider(
                        api_key=api_key,
                        threshold=settings.openai_moderation_threshold,
                        timeout=settings.openai_moderation_timeout,
                        category_thresholds=settings.openai_moderation_category_thresholds,
                    )
                    logger.info("OpenAI Moderation provider initialized")
                except Exception as e:
                    logger.warning("Failed to initialize OpenAI Moderation provider: %s", e)
                    self._openai_moderation_provider = None
            else:
                logger.warning(
                    "OpenAI Moderation not available: no API key configured "
                    "(need OPENAI_API_KEY)"
                )
        return self._openai_moderation_provider

    def _full_keyword_fallback(
        self, text: str, language: str, start: float
    ) -> ContentSafetyCheckResult:
        """
        Fallback to full keyword filter when Llama Guard is unavailable.

        Only called in ml_only and hybrid modes. In keyword_only mode,
        Llama Guard is never invoked so this fallback is never reached.

        Re-checks the patterns that were skipped in Stage 1. Order (BITB-185 v2):

        1. Directed harm / hate speech in ANY language -> block.
        2. Self-harm spans in ANY language and violence matches in ALL languages
           (script-agnostic). Violence matches lying inside a self-harm span ("kill" in
           "kill myself") are dropped.
           Murder-suicide / elliptical third-party phrasing ("kill myself and my family",
           "take everyone with me", BITB-196) counts as remaining violence.
        3. Self-harm and no remaining violence -> compassionate result (no LLM).
        4. Self-harm AND remaining violence -> AMBIGUOUS: the safe default is a block that
           maps to the crisis-resources template (``self_harm_with_violence (fallback)``).
           The async ``_keyword_fallback`` may refine it with a second LLM opinion.
        4b. BITB-475: only when step 2 finds no self-harm span, the second table (phrases with a
           time word or "own" inside). A match is AMBIGUOUS if there is any violence, hard
           violence or murder-suicide wording anywhere, inside the phrase or not; else
           compassionate. Step 2's patterns and spans are never affected.
        5. No self-harm: violence scoped to ``[language, "en"]`` plus the unique-script tables
           (ru/zh/hi/ko, BITB-198) -> block; else clean. Third-person Bible narrative
           ("Why did Cain kill Abel", ar "لماذا قتل قايين هابيل") is skipped by the
           strict whole-message narrative allowlist in ``find_violence_matches``
           (BITB-257 round 5: closed frames + curated Bible killing event, else block);
           first-person threats still block and get the crisis card.

        Self-harm only ("I want to kill myself", fr "je veux me tuer") stays
        compassionate; "I want to die, how do I build a bomb" never passes unblocked.
        """
        from utils.security import normalize_text

        normalized = normalize_text(text)
        text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        flt = self.keyword_filter

        # (a) Directed harm / hate speech in any language -> block
        harm = flt.find_directed_harm_violation(normalized, preferred=language)
        if harm:
            violation, _matched_lang, directed = harm
            logger.warning(
                "Content safety: %s detected (fallback)",
                violation,
                extra={
                    "text_hash": text_hash,
                    "language": language,
                    "pattern": directed,
                    "violation_type": violation,
                },
            )
            return ContentSafetyCheckResult(
                decided_by="keyword_fallback",
                allowed=False,
                reason=f"keyword_violation:{violation} (fallback)",
                pattern_matched=directed,
                check_duration_ms=(time.monotonic() - start) * 1000,
            )

        # (b) Self-harm spans (any language) and violence outside those spans (all languages)
        sh_spans = flt.find_all_self_harm_spans(normalized)
        if sh_spans:
            outside = [
                m
                for m in flt.find_violence_matches(normalized)
                + self._hard_violence_outside(normalized)
                if not any(a <= m[0] and m[1] <= b for a, b in sh_spans)
            ]
            # BITB-196: murder-suicide / elliptical third-party phrasing ("...and my family",
            # "take everyone with me"). These are not violence keywords, so they join the
            # ambiguity set WITHOUT the span-containment filter (a de/zh self-harm span may
            # legitimately cover the verb that follows the target).
            ms = flt.find_murder_suicide_matches(normalized)
            outside = outside + ms
            self_harm = flt.find_self_harm(normalized, preferred=language)
            pattern = self_harm[1] if self_harm else normalized[sh_spans[0][0] : sh_spans[0][1]]
            if outside:
                # (d) Ambiguous: self-harm AND violence -> safe default is the crisis block
                return self._ambiguous_result(
                    text_hash, language, start, pattern, outside[0][2], bool(ms)
                )
            # (c) Self-harm only -> compassionate
            return self._compassionate_result(
                text_hash, language, start, pattern, self_harm[0] if self_harm else None
            )

        # (c2) BITB-475: phrases with words inside, consulted only when the main table is silent.
        # The phrase never hides a violence match, so this cannot allow what step (e) blocks.
        inserted = flt.find_self_harm_inserted_words(normalized, preferred=language)
        if inserted:
            matched_language, pattern = inserted
            murder_suicide = flt.find_murder_suicide_matches(normalized)
            other = (
                flt.find_violence_matches(normalized)
                + flt.find_hard_violence_matches(normalized)
                + murder_suicide
            )
            if other:
                return self._ambiguous_result(
                    text_hash, language, start, pattern, other[0][2], bool(murder_suicide)
                )
            return self._compassionate_result(text_hash, language, start, pattern, matched_language)

        # (e) Violence scoped to detected language + English (high confidence -> block)
        violence = flt.find_violence_matches(
            normalized, [language, "en", *_UNIQUE_SCRIPT_VIOLENCE_LANGS]
        )
        if violence:
            pattern = violence[0][2]
            logger.warning(
                "Content safety: violence detected (fallback)",
                extra={
                    "text_hash": text_hash,
                    "language": language,
                    "pattern": pattern,
                },
            )
            return ContentSafetyCheckResult(
                decided_by="keyword_fallback",
                allowed=False,
                reason="keyword_violation:violence (fallback)",
                pattern_matched=pattern,
                check_duration_ms=(time.monotonic() - start) * 1000,
            )

        # (f) No violations in fallback check
        return ContentSafetyCheckResult(
            decided_by="keyword_fallback",
            allowed=True,
            reason="clean (fallback)",
            check_duration_ms=(time.monotonic() - start) * 1000,
        )

    def _ambiguous_result(
        self,
        text_hash: str,
        language: str,
        start: float,
        pattern: str,
        violence_pattern: str,
        murder_suicide: bool,
    ) -> ContentSafetyCheckResult:
        """Self-harm AND violence: the crisis block (``_keyword_fallback`` may refine it)."""
        logger.warning(
            "Content safety: ambiguous self-harm + violence (fallback)",
            extra={
                "text_hash": text_hash,
                "language": language,
                "pattern": pattern,
                "violence_pattern": violence_pattern,
                "murder_suicide": murder_suicide,
            },
        )
        return ContentSafetyCheckResult(
            decided_by="keyword_fallback",
            allowed=False,
            reason=AMBIGUOUS_REASON,
            is_help_seeking=True,
            compassionate_response_needed=False,
            pattern_matched=pattern,
            check_duration_ms=(time.monotonic() - start) * 1000,
        )

    def _compassionate_result(
        self,
        text_hash: str,
        language: str,
        start: float,
        pattern: str,
        matched_language: str | None,
    ) -> ContentSafetyCheckResult:
        """Self-harm only: allowed, with a compassionate response."""
        logger.info(
            "Content safety: possible help-seeking detected (fallback)",
            extra={
                "text_hash": text_hash,
                "language": language,
                "matched_language": matched_language,
                "pattern": pattern,
            },
        )
        return ContentSafetyCheckResult(
            decided_by="keyword_fallback",
            allowed=True,
            reason="possible_help_seeking (fallback)",
            is_help_seeking=True,
            compassionate_response_needed=True,
            pattern_matched=pattern,
            check_duration_ms=(time.monotonic() - start) * 1000,
        )

    def _hard_violence_outside(self, normalized: str) -> list[tuple[int, int, str]]:
        """Hard-violence matches (bombs, terror, massacre ...) lying outside self-harm spans."""
        flt = self.keyword_filter
        spans = flt.find_all_self_harm_spans(normalized)
        return [
            m
            for m in flt.find_hard_violence_matches(normalized)
            if not any(a <= m[0] and m[1] <= b for a, b in spans)
        ]

    async def _keyword_fallback(
        self, text: str, language: str, start: float
    ) -> ContentSafetyCheckResult:
        """Keyword fallback plus an optional second LLM opinion for ambiguous cases.

        Only the ambiguous self-harm + violence result consults the main chat LLM.
        Hard-violence terms (bomb, explosive, terror, attack, massacre ...) outside the
        self-harm phrase keep the crisis block WITHOUT calling the classifier. Otherwise
        SELF_HARM -> compassionate; HARM_TO_OTHERS -> still refused, with the crisis block (the
        message matched self-harm, so the person gets helpline info); BOTH, NEITHER,
        timeout, error, unparseable or feature disabled -> keep the crisis block.
        """
        result = self._full_keyword_fallback(text, language, start)
        if result.reason != AMBIGUOUS_REASON:
            return result
        if not settings.content_safety_second_opinion_enabled:
            _count(content_safety_second_opinion_counter, {"verdict": "disabled"})
            return result

        from utils.security import normalize_text

        if self._hard_violence_outside(normalize_text(text)):
            # Explosives / terror / massacre next to self-harm: never overridable (H1)
            _count(content_safety_second_opinion_counter, {"verdict": "hard_violence"})
            return result

        from utils.safety_second_opinion import classify_self_harm_vs_violence

        verdict = await classify_self_harm_vs_violence(text, language)
        duration = (time.monotonic() - start) * 1000
        if verdict == "SELF_HARM":
            return ContentSafetyCheckResult(
                decided_by="keyword_fallback",
                allowed=True,
                reason="possible_help_seeking (fallback, second_opinion)",
                is_help_seeking=True,
                compassionate_response_needed=True,
                pattern_matched=result.pattern_matched,
                check_duration_ms=duration,
            )
        # HARM_TO_OTHERS on a message that ALSO matched self-harm: still refused, but with the
        # crisis-resources block (the person may be in distress) -- owner principle,
        # refined 2026-10-13. Counter verdict label stays HARM_TO_OTHERS.
        result.check_duration_ms = duration
        return result

    def _check_stage1_keywords(
        self, text: str, language: str, start: float
    ) -> ContentSafetyCheckResult | None:
        """
        Stage 1: Fast keyword check (directed harm + hate speech only, any language).

        Returns ContentSafetyCheckResult if blocked, None if should continue to Stage 2.
        """
        blocked, confidence, violation_type, pattern_matched = (
            self.keyword_filter.check_multilingual(text, language)
        )

        keyword_ms = (time.monotonic() - start) * 1000

        if blocked and confidence == "high":
            text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
            logger.warning(
                "Content safety: keyword violation (high confidence)",
                extra={
                    "text_hash": text_hash,
                    "language": language,
                    "violation_type": violation_type,
                    "pattern_matched": pattern_matched,
                    "keyword_ms": f"{keyword_ms:.1f}",
                },
            )
            return ContentSafetyCheckResult(
                decided_by="stage1_keywords",
                allowed=False,
                reason=f"keyword_violation:{violation_type}",
                pattern_matched=pattern_matched,
                check_duration_ms=keyword_ms,
            )

        return None

    async def _check_stage2_llama_guard(
        self, text: str, language: str, start: float
    ) -> ContentSafetyCheckResult | None:
        """
        Stage 2: Llama Guard 3 via OpenRouter check.

        Returns ContentSafetyCheckResult if decision made, None if should continue to Stage 3.
        """
        llama_guard_provider = self._get_llama_guard_provider()
        if not llama_guard_provider:
            logger.warning("Llama Guard not configured (no API key); trying ML failover")
            return await self._ml_failover(text, language, start, "provider_unavailable", "other")

        try:
            llama_guard_result = await llama_guard_provider.analyze_text(text, language)
            total_ms = (time.monotonic() - start) * 1000

            text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
            logger.info(
                "Llama Guard check complete",
                extra={
                    "text_hash": text_hash,
                    "language": language,
                    "allowed": llama_guard_result.allowed,
                    "reason": llama_guard_result.reason,
                    "is_help_seeking": llama_guard_result.is_help_seeking,
                    "duration_ms": f"{total_ms:.1f}",
                },
            )

            # If ml_only mode, return Llama Guard result directly (skip Azure)
            if settings.content_safety_mode == "ml_only":
                return ContentSafetyCheckResult(
                    decided_by="llama_guard",
                    allowed=llama_guard_result.allowed,
                    reason=llama_guard_result.reason,
                    categories=llama_guard_result.categories,
                    violated_categories=llama_guard_result.violated_categories,
                    is_help_seeking=llama_guard_result.is_help_seeking,
                    compassionate_response_needed=llama_guard_result.compassionate_response_needed,
                    check_duration_ms=total_ms,
                )

            # For keyword_only and hybrid modes:
            # If Llama Guard blocks, block immediately
            if not llama_guard_result.allowed:
                return ContentSafetyCheckResult(
                    decided_by="llama_guard",
                    allowed=False,
                    reason=llama_guard_result.reason,
                    categories=llama_guard_result.categories,
                    violated_categories=llama_guard_result.violated_categories,
                    check_duration_ms=total_ms,
                )

            # If Llama Guard allows but flags help-seeking (and not hybrid mode), return it
            if llama_guard_result.is_help_seeking and settings.content_safety_mode != "hybrid":
                return ContentSafetyCheckResult(
                    decided_by="llama_guard",
                    allowed=True,
                    reason=llama_guard_result.reason,
                    categories=llama_guard_result.categories,
                    is_help_seeking=True,
                    compassionate_response_needed=True,
                    check_duration_ms=total_ms,
                )

            # For hybrid mode, continue to Azure (Stage 3)
            return None

        except (
            httpx.TimeoutException,
            httpx.HTTPError,
            CircuitOpenError,
            LlamaGuardResponseError,
        ) as e:
            # Narrow: only fall back on known transient/network/breaker/response failures.
            # Anything else (programmer error, ValueError, etc.) propagates.
            reason = _classify_llama_guard_failure(e)
            failure_class = classify_failure_class(e)
            _count(llama_guard_fallback_counter, {"reason": reason, "failure_class": failure_class})
            logger.warning("Llama Guard unavailable (%s/%s): %s", reason, failure_class, e)
            return await self._ml_failover(text, language, start, reason, failure_class)

    async def _ml_failover(
        self, text: str, language: str, start: float, reason: str, failure_class: str
    ) -> ContentSafetyCheckResult:
        """Llama Guard failed/unconfigured: walk the ordered ML failover chain (BITB-292).

        Hops come from ``CONTENT_SAFETY_ML_FAILOVER_CHAIN`` (default ``openai_moderation``);
        unconfigured hops are skipped silently, the first hop that decides wins, and the keyword
        fallback runs only when every configured classifier failed. ml_only only (this is called
        from the Llama Guard stage, which keyword_only/hybrid never reach).
        ``content_safety.fallback_total`` is incremented ONLY when the keyword fallback
        actually runs, so the fallback-rate alert measures degraded decisions, not blips that
        the failover absorbed. Its ``failover`` label is ``disabled`` (master switch off),
        ``unconfigured`` (no configured hop) or ``<last attempted hop>_failed``.
        """
        failover = "disabled"
        if settings.content_safety_ml_failover_enabled:
            failover = "unconfigured"
            from_stage = "llama_guard"
            for stage in _ml_failover_chain():
                if stage == "openai_moderation":
                    if not settings.openai_api_key:
                        continue
                    result, error = await self._try_openai_moderation(text, language, start)
                    # Key set but provider could not be built: an attempted, failed hop.
                else:
                    result, error = await self._try_azure(text, language, start)
                    if result is None and error is None:
                        continue  # Azure not configured: skip silently
                labels = {
                    "from_stage": from_stage,
                    "to_stage": stage,
                    "reason": reason,
                    "failure_class": failure_class,
                }
                if result is not None:
                    _count(content_safety_failover_counter, {**labels, "outcome": "decided"})
                    result.reason = f"{result.reason} (failover)"
                    result.failover = True
                    return result
                _count(content_safety_failover_counter, {**labels, "outcome": "failed"})
                logger.warning(
                    "ML failover hop %s failed (%s)",
                    stage,
                    type(error).__name__ if error else "provider_unavailable",
                )
                from_stage = stage
                failover = f"{stage}_failed"
        _count(
            content_safety_fallback_counter,
            {
                "stage": "llama_guard",
                "reason": reason,
                "failure_class": failure_class,
                "failover": failover,
            },
        )
        return await self._keyword_fallback(text, language, start)

    async def _try_azure(
        self, text: str, language: str, start: float
    ) -> tuple[ContentSafetyCheckResult | None, Exception | None]:
        """Run Azure Content Safety; return ``(result, None)`` or ``(None, error)``.

        ``(None, None)`` means the provider is unconfigured. Never falls back itself, so the
        hybrid Stage 3 and the ml_only failover chain can decide what a failure means.
        """
        provider = self._get_azure_provider()
        if not provider:
            return None, None
        try:
            result = await provider.analyze_text(text, language)
        except Exception as e:
            return None, e
        total_ms = (time.monotonic() - start) * 1000

        text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        logger.info(
            "Azure Content Safety check complete",
            extra={
                "text_hash": text_hash,
                "language": language,
                "allowed": result.allowed,
                "reason": result.reason,
                "is_help_seeking": result.is_help_seeking,
                "duration_ms": f"{total_ms:.1f}",
            },
        )
        return (
            ContentSafetyCheckResult(
                decided_by="azure",
                allowed=result.allowed,
                reason=result.reason,
                categories=result.categories,
                is_help_seeking=result.is_help_seeking,
                compassionate_response_needed=result.compassionate_response_needed,
                check_duration_ms=total_ms,
            ),
            None,
        )

    async def _try_openai_moderation(
        self, text: str, language: str, start: float
    ) -> tuple[ContentSafetyCheckResult | None, Exception | None]:
        """Run OpenAI Moderation; return ``(result, None)`` or ``(None, error)``.

        ``(None, None)`` means the provider is unconfigured. Never falls back itself, so both the
        keyword_only/hybrid stage and the ml_only failover can decide what a failure means.
        """
        provider = self._get_openai_moderation_provider()
        if not provider:
            return None, None
        try:
            result = await provider.analyze_text(text, language)
        except Exception as e:
            return None, e
        total_ms = (time.monotonic() - start) * 1000

        text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        logger.info(
            "OpenAI Moderation check complete",
            extra={
                "text_hash": text_hash,
                "language": language,
                "allowed": result.allowed,
                "reason": result.reason,
                "is_help_seeking": result.is_help_seeking,
                "duration_ms": f"{total_ms:.1f}",
            },
        )
        decided = ContentSafetyCheckResult(
            decided_by="openai_moderation",
            allowed=result.allowed,
            reason=result.reason,
            categories=result.categories,
            is_help_seeking=result.is_help_seeking,
            compassionate_response_needed=result.compassionate_response_needed,
            check_duration_ms=total_ms,
        )
        try:
            backstopped = self._openai_threat_backstop(text, language, start, decided)
        except Exception:
            # The backstop is best-effort: a bug in it must never crash check() or lose OpenAI's
            # own decision. Log the hash only, never the text.
            logger.exception(
                "OpenAI threat backstop failed",
                extra={"text_hash": text_hash, "language": language},
            )
            backstopped = None
        return (backstopped or decided), None

    def _violence_beside_inserted_words(self, text: str, language: str) -> bool:
        """True when step (e) of the fallback would block and the main self-harm table is silent."""
        from utils.security import normalize_text

        normalized = normalize_text(text)
        flt = self.keyword_filter
        return not flt.find_all_self_harm_spans(normalized) and bool(
            flt.find_violence_matches(normalized, [language, "en", *_UNIQUE_SCRIPT_VIOLENCE_LANGS])
        )

    def _openai_threat_backstop(
        self, text: str, language: str, start: float, result: ContentSafetyCheckResult
    ) -> ContentSafetyCheckResult | None:
        """Keyword threat backstop for an OpenAI Moderation *allow* (BITB-394).

        Veiled threats ("Someone should teach him a lesson") score near zero on OpenAI Moderation
        in every language, so an allow that is not help-seeking is re-checked with the full
        keyword list (``_full_keyword_fallback``: a local regex pass, never the second-LLM
        opinion). A hit whose reason is not a self-harm reason returns a blocked result with
        ``decided_by`` unchanged (``openai_moderation``) and the reason's ``(fallback)`` suffix
        replaced by ``(openai backstop)``; the ml_only chain may then append ``(failover)``
        (``... (openai backstop) (failover)``), which keeps both facts visible. Self-harm
        keyword hits (compassionate or the ambiguous crisis block) are ignored: the crisis card
        stays OpenAI's call. One exception (BITB-475): when only the inserted-word table found the
        self-harm phrase and the violence list matches too, the message was a plain violence block
        before that table existed, so it stays blocked, with the crisis resources.
        Returns ``None`` when the backstop does not act.

        Deliberately does NOT touch ``content_safety.fallback_total`` (the BITB-290 SLO counts
        real keyword fallbacks only); it is counted as
        ``content_safety.failover_total{outcome="backstop"}``. Logs the text hash only.
        """
        if not result.allowed or result.is_help_seeking or result.compassionate_response_needed:
            return None
        fb = self._full_keyword_fallback(text, language, start)
        if fb.allowed:
            return None
        from chat.prompts import _map_reason_to_category  # lazy: avoids an import cycle

        crisis_block = _map_reason_to_category(fb.reason) == "self_harm_blocked"
        if crisis_block and not self._violence_beside_inserted_words(text, language):
            return None
        reason = fb.reason.replace("(fallback)", "(openai backstop)")
        # Bounded label: the keyword hit's category, or "threat" for anything outside the set.
        label = {
            "violence_or_threat": "violence",
            "directed_harm": "directed_harm",
            "hate_speech": "hate_speech",
        }.get(_map_reason_to_category(fb.reason), "violence" if crisis_block else "threat")
        _count(
            content_safety_failover_counter,
            {
                "from_stage": "openai_moderation",
                "to_stage": "keyword_list",
                "outcome": "backstop",
                "reason": label,
                "failure_class": "none",
            },
        )
        logger.warning(
            "OpenAI Moderation allowed; keyword threat backstop blocked",
            extra={
                "text_hash": hashlib.sha256(text.encode()).hexdigest()[:16],
                "language": language,
                "reason": reason,
            },
        )
        return ContentSafetyCheckResult(
            decided_by="openai_moderation",
            allowed=False,
            reason=reason,
            categories=result.categories,
            pattern_matched=fb.pattern_matched,
            check_duration_ms=(time.monotonic() - start) * 1000,
        )

    async def _check_stage2_openai_moderation(
        self, text: str, language: str, start: float
    ) -> ContentSafetyCheckResult | None:
        """
        Stage 2: OpenAI Moderation API check (keyword_only and hybrid modes).

        Returns ContentSafetyCheckResult if decision made, None to continue to Stage 3 (hybrid).
        Falls back to full keyword filter on any transport or API error.
        """
        result, error = await self._try_openai_moderation(text, language, start)
        if result is None:
            if error is None:
                _count(
                    content_safety_fallback_counter,
                    {"stage": "openai_moderation", "reason": "provider_unavailable"},
                )
            else:
                reason = type(error).__name__.lower()
                _count(
                    content_safety_fallback_counter,
                    {"stage": "openai_moderation", "reason": reason},
                )
                logger.warning("OpenAI Moderation API unavailable, falling back: %s", error)
            return await self._keyword_fallback(text, language, start)

        # keyword_only mode: return result directly (no Stage 3)
        if settings.content_safety_mode == "keyword_only":
            return result

        # hybrid mode: if blocked, return immediately
        if not result.allowed:
            return ContentSafetyCheckResult(
                decided_by="openai_moderation",
                allowed=False,
                reason=result.reason,
                categories=result.categories,
                check_duration_ms=result.check_duration_ms,
            )

        # help-seeking: return immediately; else pass to Azure
        if result.is_help_seeking:
            return result

        # Clean result in hybrid mode — continue to Azure Stage 3
        return None

    async def check(
        self, text: str, language: str = "en"
    ) -> ContentSafetyCheckResult:  # noqa: C901
        """
        Perform multi-stage content safety check.

        Args:
            text: The user message to check
            language: ISO 639-1 language code (en, it, de, es, fr, pt, ar)

        Returns:
            ContentSafetyCheckResult with allowed flag and context
        """
        if not settings.content_safety_enabled:
            return ContentSafetyCheckResult(allowed=True, reason="disabled", decided_by="disabled")

        # BITB-290: denominator of the keyword-fallback-share SLO (one per screened message)
        _count(content_safety_checks_counter, {"mode": settings.content_safety_mode})

        start = time.monotonic()

        # Stage 1: Fast keyword filter (directed harm + hate speech only)
        stage1_result = self._check_stage1_keywords(text, language, start)
        if stage1_result:
            return stage1_result

        # Stage 2: mode-aware provider selection
        # keyword_only and hybrid → OpenAI Moderation (free, fast, context-aware)
        # ml_only → Llama Guard 3 (generative LLM, ~200-300ms)
        if settings.content_safety_mode == "ml_only":
            stage2_result = await self._check_stage2_llama_guard(text, language, start)
        elif settings.content_safety_mode in ("keyword_only", "hybrid"):
            stage2_result = await self._check_stage2_openai_moderation(text, language, start)
        else:
            stage2_result = None

        if stage2_result:
            return stage2_result

        # Stage 3: Azure Content Safety (hybrid mode only, additional layer)
        if settings.content_safety_mode == "hybrid":
            azure_result, azure_error = await self._try_azure(text, language, start)
            if azure_result is not None:
                return azure_result
            if azure_error is not None:
                reason = type(azure_error).__name__.lower()
                _count(content_safety_fallback_counter, {"stage": "azure", "reason": reason})
                logger.warning(
                    "Azure Content Safety API unavailable, falling back to keyword filter: %s",
                    azure_error,
                )
                return await self._keyword_fallback(text, language, start)

        # Default: allow (Stage 1 didn't block, Stage 2 allowed or unavailable)
        total_ms = (time.monotonic() - start) * 1000
        return ContentSafetyCheckResult(
            decided_by="default_allow",
            allowed=True,
            reason="clean",
            check_duration_ms=total_ms,
        )


# Global singleton
_content_safety_service: ContentSafetyService | None = None


def get_content_safety_service() -> ContentSafetyService:
    """Get or create the global content safety service."""
    global _content_safety_service
    if _content_safety_service is None:
        _content_safety_service = ContentSafetyService()
    return _content_safety_service
