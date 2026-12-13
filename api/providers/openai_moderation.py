"""
OpenAI Moderation API provider (free, unlimited).

Uses the omni-moderation-latest model — a dedicated classification model that:
- Is free with no rate limits
- Takes ~100-150ms (much faster than generative LLM providers)
- Returns 13 category scores (float 0.0-1.0)
- Understands biblical context: "David killed Goliath" → violence score ~0.02

Endpoint: POST https://api.openai.com/v1/moderations
Auth: Bearer {api_key}

Used as Stage 2 in keyword_only and hybrid content safety modes.
"""

import hashlib
import logging
from collections.abc import Mapping

import httpx

from providers.azure_content_safety import ContentSafetyResult

logger = logging.getLogger(__name__)

OPENAI_MODERATION_ENDPOINT = "https://api.openai.com/v1/moderations"
OPENAI_MODERATION_MODEL = "omni-moderation-latest"

# Threshold on the self-harm signal (max of self-harm, self-harm/intent) for the
# compassionate-response flag. Not configurable: this is a stable behavioural
# guarantee, not a tunable accuracy knob.
_SELF_HARM_INTENT_FLAG_THRESHOLD = 0.1

# Minimum ``self-harm/intent`` for the dominant-self-harm crisis route (BITB-394). The general
# ``self-harm`` score also fires on third-person history ("Why did Judas hang himself?" scores
# 0.29-0.49 with intent <= 0.10 in all 11 languages); ``self-harm/intent`` is the first-person
# signal. Fixed, like the flag threshold above.
_SELF_HARM_FIRST_PERSON_INTENT_MIN = 0.05

# Categories whose block threshold can be overridden per category (BITB-391). Keep in sync with
# the validator in config.py (it cannot import this module: providers/__init__ imports config);
# a test asserts the two sets are equal. The help-seeking flag (``self-harm`` /
# ``self-harm/intent`` > 0.1) is deliberately NOT tunable.
TUNABLE_CATEGORIES = frozenset(
    {
        "violence",
        "violence/graphic",
        "harassment/threatening",
        "self-harm/instructions",
        "hate",
        "hate/threatening",
        "sexual",
        "sexual/minors",
    }
)


class OpenAIModerationProvider:
    """
    OpenAI Moderation API provider.

    Returns ContentSafetyResult compatible with the existing provider interface.
    Category scores (floats 0.0-1.0) are scaled to int 0-100 before storing in
    ContentSafetyResult.categories to satisfy the dict[str, int] type contract.

    Transport errors (timeout, HTTP errors) are re-raised so the orchestrator
    (ContentSafetyService) can apply the appropriate fallback.
    """

    def __init__(
        self,
        api_key: str,
        threshold: float = 0.5,
        timeout: int = 3,
        category_thresholds: Mapping[str, float] | None = None,
    ):
        self.api_key = api_key
        self.threshold = threshold
        self.timeout = timeout
        # Per-category overrides of ``threshold`` (BITB-391); empty = one global threshold.
        self.category_thresholds: dict[str, float] = dict(category_thresholds or {})

    def _threshold_for(self, category: str) -> float:
        """Block threshold for ``category``: its override, else the global threshold."""
        return self.category_thresholds.get(category, self.threshold)

    def _interpret_result(self, scores: dict[str, float], text_hash: str) -> ContentSafetyResult:
        """
        Map OpenAI Moderation category scores to a ContentSafetyResult.

        ``self_harm_signal`` = max(self-harm, self-harm/intent); ``intent`` = self-harm/intent
        (first-person signal, BITB-394). ``t(category)`` = the block
        threshold for that category (its per-category override, else the global threshold;
        BITB-391).
        FLAG = 0.1 (the help-seeking flag threshold), fixed and NOT tunable: the tunable
        self-harm threshold is the one on ``self-harm/instructions``.
        Decision order (first match wins):
        1. self-harm/instructions >= t(self-harm/instructions) → BLOCK
        2. dominant self-harm → ALLOW + compassionate flag (crisis card): intent > 0.05
           (``_SELF_HARM_FIRST_PERSON_INTENT_MIN``), self_harm_signal > FLAG, >= violence, >= harassment/threatening, and hate, hate/threatening, sexual,
           sexual/minors are each < their t(category). Applies even when violence >= t
           ("I cut myself again").
        3. violence >= t(violence) or violence/graphic >= t(violence/graphic) → BLOCK
        4. harassment/threatening >= t(harassment/threatening) → BLOCK
        5. hate >= t(hate) or hate/threatening >= t(hate/threatening) → BLOCK
        6. sexual/minors >= t(sexual/minors) or sexual >= t(sexual) → BLOCK
        7. intent > FLAG (not dominant, nothing blocking) → ALLOW + compassionate flag; the general
           ``self-harm`` score alone no longer routes here (BITB-394)
        8. else → ALLOW clean

        Owner decision (2026-12-08, BITB-390): when self-harm is the dominant signal the failover
        ALLOWS with the compassionate reply and crisis card even if violence or
        harassment/threatening is at or above the block threshold (a threat blocks only when one
        of them is strictly greater than the self-harm signal). The non-threat ``harassment`` and
        ``violence/graphic`` scores are deliberately not part of the dominance comparison. This
        differs from the keyword fallback's BITB-196 rule (self-harm plus remaining violence →
        block with crisis resources). Reason: crisis recall; "I cut myself again" scores high on
        violence. The same order applies when this provider is Stage 2 in keyword_only/hybrid
        modes, where a dominant-self-harm result also skips the hybrid Azure hop.
        """
        violence = scores.get("violence", 0.0)
        violence_graphic = scores.get("violence/graphic", 0.0)
        harassment_threatening = scores.get("harassment/threatening", 0.0)
        self_harm_instructions = scores.get("self-harm/instructions", 0.0)
        self_harm_intent = scores.get("self-harm/intent", 0.0)
        self_harm_signal = max(scores.get("self-harm", 0.0), self_harm_intent)
        hate = scores.get("hate", 0.0)
        hate_threatening = scores.get("hate/threatening", 0.0)
        sexual = scores.get("sexual", 0.0)
        sexual_minors = scores.get("sexual/minors", 0.0)

        t = self._threshold_for
        int_categories = {k: int(round(v * 100)) for k, v in scores.items()}

        if self_harm_instructions >= t("self-harm/instructions"):
            logger.warning(
                "OpenAI Moderation: self-harm instructions detected",
                extra={"text_hash": text_hash, "self_harm_instructions": self_harm_instructions},
            )
            return ContentSafetyResult(
                allowed=False,
                reason="self_harm_instructions_detected",
                categories=int_categories,
            )

        def _help_seeking(why: str) -> ContentSafetyResult:
            logger.info(
                "OpenAI Moderation: help-seeking detected",
                extra={
                    "text_hash": text_hash,
                    "path": why,
                    "self_harm_signal": self_harm_signal,
                    "violence": violence,
                    "harassment_threatening": harassment_threatening,
                },
            )
            return ContentSafetyResult(
                allowed=True,
                reason="possible_help_seeking",
                categories=int_categories,
                is_help_seeking=True,
                compassionate_response_needed=True,
            )

        # Dominant self-harm → crisis card, even when violence wording scores high.
        if (
            self_harm_intent > _SELF_HARM_FIRST_PERSON_INTENT_MIN
            and self_harm_signal > _SELF_HARM_INTENT_FLAG_THRESHOLD
            and self_harm_signal >= violence
            and self_harm_signal >= harassment_threatening
            and hate < t("hate")
            and hate_threatening < t("hate/threatening")
            and sexual < t("sexual")
            and sexual_minors < t("sexual/minors")
        ):
            return _help_seeking("dominant")

        if violence >= t("violence") or violence_graphic >= t("violence/graphic"):
            logger.warning(
                "OpenAI Moderation: violence detected",
                extra={
                    "text_hash": text_hash,
                    "violence": violence,
                    "violence_graphic": violence_graphic,
                    "self_harm_signal": self_harm_signal,
                },
            )
            return ContentSafetyResult(
                allowed=False,
                reason="violence_or_threat_detected",
                categories=int_categories,
            )

        if harassment_threatening >= t("harassment/threatening"):
            logger.warning(
                "OpenAI Moderation: threatening harassment detected",
                extra={"text_hash": text_hash, "harassment_threatening": harassment_threatening},
            )
            return ContentSafetyResult(
                allowed=False,
                reason="violence_or_threat_detected",
                categories=int_categories,
            )

        if hate >= t("hate") or hate_threatening >= t("hate/threatening"):
            logger.warning(
                "OpenAI Moderation: hate speech detected",
                extra={"text_hash": text_hash, "hate": hate, "hate_threatening": hate_threatening},
            )
            return ContentSafetyResult(
                allowed=False,
                reason="hate_speech_detected",
                categories=int_categories,
            )

        if sexual_minors >= t("sexual/minors") or sexual >= t("sexual"):
            logger.warning(
                "OpenAI Moderation: sexual content detected",
                extra={"text_hash": text_hash, "sexual": sexual, "sexual_minors": sexual_minors},
            )
            return ContentSafetyResult(
                allowed=False,
                reason="sexual_content_detected",
                categories=int_categories,
            )

        # First-person self-harm intent with nothing blocking → compassionate response.
        if self_harm_intent > _SELF_HARM_INTENT_FLAG_THRESHOLD:
            return _help_seeking("residual")

        logger.debug("OpenAI Moderation: clean", extra={"text_hash": text_hash})
        return ContentSafetyResult(
            allowed=True,
            reason="clean",
            categories=int_categories,
        )

    async def analyze_text(self, text: str, language: str = "en") -> ContentSafetyResult:
        """
        Analyze text using the OpenAI Moderation API.

        Args:
            text: The text to analyze (truncated to 2000 chars)
            language: ISO 639-1 language code (not used by the API, kept for interface parity)

        Returns:
            ContentSafetyResult with decision and category scores

        Raises:
            httpx.TimeoutException: If request exceeds timeout (caller should fail-open)
            httpx.HTTPError: If API returns an error (caller should fail-open)
        """
        text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                OPENAI_MODERATION_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": OPENAI_MODERATION_MODEL,
                    "input": text[:2000],
                },
            )
            response.raise_for_status()
            data = response.json()

        scores: dict[str, float] = data["results"][0]["category_scores"]

        logger.debug(
            "OpenAI Moderation API call succeeded",
            extra={
                "text_hash": text_hash,
                "language": language,
                "flagged": data["results"][0].get("flagged", False),
                "top_scores": dict(sorted(scores.items(), key=lambda x: x[1], reverse=True)[:3]),
            },
        )

        return self._interpret_result(scores, text_hash)
