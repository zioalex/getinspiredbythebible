"""Retrieval-evaluation runner (BITB-139 P3).

Runs golden-set queries through the *real* search pipeline under different
named configurations (semantic vs. hybrid, with/without query expansion), so
the harness measures actual ranking behaviour instead of a reimplementation
of it. Read-only: never writes to the database.

Standalone bootstrap (session + providers) mirrors
``scripts/migrations/run_migrations.py`` — this module can run outside the
FastAPI app via ``scripts/run_search_eval.py --run``.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

from chat.service import ChatService
from chat.topics import detect_topics
from config import settings
from providers import EmbeddingProvider, LLMProvider
from providers.factory import create_embedding_provider, create_llm_provider
from scripture.database import async_session_factory
from scripture.search import ScriptureSearchService
from utils.language import resolve_translation
from utils.logging_config import get_logger

from .metrics import false_positives_at_k, mrr, precision_at_k, recall_at_k
from .models import GoldenCase
from .normalize import parse_verse_key

logger = get_logger(__name__)

EmbedFn = Callable[[str], Awaitable[list[float]]]


@dataclass(frozen=True)
class EvalConfig:
    """One named search configuration to evaluate."""

    name: str
    use_hybrid: bool
    use_expansion: bool
    use_topic_boost: bool = False
    similarity_threshold: float = 0.35
    semantic_weight: float = settings.hybrid_search_semantic_weight
    keyword_weight: float = settings.hybrid_search_keyword_weight
    max_verses: int = max(settings.max_context_verses, 10)
    topic_boost_factor: float = settings.topic_boost_factor


# Named registry consumed by the CLI's --config flag. ``topic_boosted`` runs
# the real boosted ranking path (``search_hybrid_boosted`` /
# ``search_boosted``, the ``verse_topics`` LEFT JOIN) — boost topics come
# from ``detect_topics(query)``, the same keyword tagger production uses, so
# a query the tagger doesn't tag is unboosted by design, exactly like prod.
# Requires a populated ``verse_topics`` (``scripts/populate_verse_topics.py``)
# or the run hard-errors (BITB-104) rather than reporting unboosted numbers
# under a boosted name.
EVAL_CONFIGS: dict[str, EvalConfig] = {
    "baseline_semantic": EvalConfig("baseline_semantic", use_hybrid=False, use_expansion=False),
    "expansion_semantic": EvalConfig("expansion_semantic", use_hybrid=False, use_expansion=True),
    "hybrid": EvalConfig("hybrid", use_hybrid=True, use_expansion=False),
    "hybrid_expansion": EvalConfig("hybrid_expansion", use_hybrid=True, use_expansion=True),
    "topic_boosted": EvalConfig(
        "topic_boosted", use_hybrid=True, use_expansion=False, use_topic_boost=True
    ),
}

DEFAULT_AB: tuple[str, str] = ("baseline_semantic", "expansion_semantic")


class EmptyVerseTopicsError(RuntimeError):
    """Raised when a topic-boosted config is run against a translation whose
    ``verse_topics`` rows are empty (BITB-104).

    Replacing one silent fallback (the old no-op) with another would miss
    the point of this story, so this is a hard error, not a warning.
    """


# BITB-107: openai's SDK exceptions (e.g. APIConnectionError) have a fixed,
# uninformative __str__() -- "Connection error." regardless of what actually
# went wrong. The real cause is chained onto __cause__/__context__ (e.g. an
# httpx/h11 LocalProtocolError from an illegal header value), which bare
# str(exc) discards. Cap how many links we walk and how long the resulting
# string gets so one pathological chain can't blow up a log line or the JSON
# report.
_MAX_EXCEPTION_CHAIN_LINKS = 3
_MAX_EXCEPTION_CHAIN_CHARS = 500


def _describe_exception(exc: BaseException) -> str:
    """Render ``exc`` plus up to ``_MAX_EXCEPTION_CHAIN_LINKS`` of its cause
    chain as one string, e.g.
    ``"APIConnectionError: Connection error. <- LocalProtocolError: ..."``.

    Walks ``__cause__`` first (an explicit ``raise ... from ...``, which is
    what the openai SDK and httpx use) and falls back to ``__context__`` (an
    implicit chain from raising inside an ``except`` block) when there is no
    explicit cause, so this works for both.
    """
    parts: list[str] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and len(parts) < _MAX_EXCEPTION_CHAIN_LINKS:
        if id(current) in seen:
            break  # guard against a (pathological) reference cycle
        seen.add(id(current))
        parts.append(f"{type(current).__name__}: {current}")
        current = current.__cause__ or current.__context__
    description = " <- ".join(parts)
    if len(description) > _MAX_EXCEPTION_CHAIN_CHARS:
        description = description[: _MAX_EXCEPTION_CHAIN_CHARS - 1] + "…"
    return description


class Expander(Protocol):
    """Expands a query into a thematically related search query."""

    async def expand(self, query: str, language: str) -> str: ...


class ChatServiceExpander:
    """Adapts ``ChatService._expand_query`` to the ``Expander`` protocol."""

    def __init__(self, chat_service: ChatService) -> None:
        self._chat_service = chat_service

    async def expand(self, query: str, language: str) -> str:
        return await self._chat_service._expand_query(query, language)


@dataclass
class QueryResult:
    """The scored outcome of running one golden-set case through one config."""

    case_id: str
    language: str
    config: str
    retrieved: list[str]
    precision_at_5: float
    recall_at_10: float
    mrr: float
    false_positives_at_5: int
    expansion_used: bool = False
    expansion_latency_ms: float | None = None
    error: str | None = None
    boost_topics: list[str] = field(default_factory=list)
    topic_boost_applied: bool = False
    topic_boost_factor: float | None = None
    # BITB-256: similarity of the top-1 retrieved verse and whether it matched a
    # relevant matcher; feeds report.score_distribution() (low_score thresholds).
    top_score: float | None = None
    top1_is_hit: bool = False


@dataclass
class RunResult:
    """All per-query results from one evaluation run, across all configs."""

    configs: list[str]
    query_results: list[QueryResult]


def _top1_score_and_hit(verses: list, relevant: list) -> tuple[float | None, bool]:
    """Similarity of the first parseable retrieved verse and whether it is a relevant hit."""
    for verse in verses:
        key = parse_verse_key(verse.reference)
        if key is not None:
            return verse.similarity, any(matcher.matches(key) for matcher in relevant)
    return None, False


async def run_query(
    case: GoldenCase,
    config: EvalConfig,
    *,
    search_service: ScriptureSearchService,
    embed: EmbedFn,
    expander: Expander | None,
    translation_override: str | None = None,
) -> QueryResult:
    """Run one golden-set case through ``config`` and score the retrieval.

    Fail-open: any exception is caught and returned as a zero-scored error
    result so one bad query never aborts the whole run.

    ``translation_override``, when given, is used verbatim instead of calling
    ``resolve_translation()`` (BITB-107). ``resolve_translation()``'s
    language-based default is readiness-aware in the full app (skips a
    translation that isn't fully loaded+embedded), but that readiness cache
    is populated by ``api/main.py``'s background refresh, which never runs
    in this standalone CLI/CI context -- so it silently falls back to each
    language's *static* configured default (``"web"`` for English), which is
    not necessarily the translation a given corpus actually contains. This
    bit `eval-smoke` specifically: its ephemeral DB only ever loads `kjv`,
    but every English golden-set query resolved to `web` and always matched
    zero rows -- not an error, just an empty, always-zero result, so it
    reached the exit-code gate as a passing run reporting nothing.
    """
    try:
        query_embedding = await embed(case.query)

        extra_embeddings: list[list[float]] | None = None
        expansion_used = False
        expansion_latency_ms: float | None = None
        if config.use_expansion:
            if expander is None:
                raise ValueError(f"config {config.name!r} requires an expander")
            start = time.monotonic()
            expanded = await expander.expand(case.query, case.language)
            expansion_latency_ms = (time.monotonic() - start) * 1000
            if expanded != case.query:
                extra_embeddings = [await embed(expanded)]
                expansion_used = True

        translation = translation_override or resolve_translation(case.translation, case.language)

        boost_topics: list[str] = []
        if config.use_topic_boost:
            boost_topics = detect_topics(case.query, case.language)
        topic_boost_applied = bool(boost_topics)

        if config.use_hybrid and topic_boost_applied:
            results = await search_service.search_hybrid_boosted(
                query=case.query,
                boost_topics=boost_topics,
                max_verses=config.max_verses,
                max_passages=0,
                similarity_threshold=config.similarity_threshold,
                translation=translation,
                semantic_weight=config.semantic_weight,
                keyword_weight=config.keyword_weight,
                topic_boost_factor=config.topic_boost_factor,
                extra_embeddings=extra_embeddings,
                query_embedding=query_embedding,
            )
        elif config.use_hybrid:
            results = await search_service.search_hybrid(
                query=case.query,
                max_verses=config.max_verses,
                max_passages=0,
                similarity_threshold=config.similarity_threshold,
                translation=translation,
                semantic_weight=config.semantic_weight,
                keyword_weight=config.keyword_weight,
                extra_embeddings=extra_embeddings,
                query_embedding=query_embedding,
            )
        elif topic_boost_applied:
            results = await search_service.search_boosted(
                query=case.query,
                boost_topics=boost_topics,
                max_verses=config.max_verses,
                max_passages=0,
                similarity_threshold=config.similarity_threshold,
                translation=translation,
                topic_boost_factor=config.topic_boost_factor,
                extra_embeddings=extra_embeddings,
                query_embedding=query_embedding,
            )
        else:
            results = await search_service.search(
                query=case.query,
                max_verses=config.max_verses,
                max_passages=0,
                similarity_threshold=config.similarity_threshold,
                translation=translation,
                extra_embeddings=extra_embeddings,
                query_embedding=query_embedding,
            )

        retrieved_keys = [
            key for v in results.verses if (key := parse_verse_key(v.reference)) is not None
        ]
        relevant = case.relevant_matchers()
        irrelevant = case.irrelevant_matchers()

        top_score, top1_is_hit = _top1_score_and_hit(results.verses, relevant)

        return QueryResult(
            case_id=case.id,
            language=case.language,
            config=config.name,
            retrieved=[v.reference for v in results.verses],
            precision_at_5=precision_at_k(retrieved_keys, relevant, 5),
            recall_at_10=recall_at_k(retrieved_keys, relevant, 10),
            mrr=mrr(retrieved_keys, relevant),
            false_positives_at_5=false_positives_at_k(retrieved_keys, irrelevant, 5),
            expansion_used=expansion_used,
            expansion_latency_ms=expansion_latency_ms,
            boost_topics=boost_topics,
            topic_boost_applied=topic_boost_applied,
            topic_boost_factor=(config.topic_boost_factor if config.use_topic_boost else None),
            top_score=top_score,
            top1_is_hit=top1_is_hit,
        )
    except Exception as exc:  # noqa: BLE001 - fail-open per query, log and continue
        description = _describe_exception(exc)
        logger.warning(
            "search-eval query failed, scoring as zero (fail-open)",
            extra={"case_id": case.id, "config": config.name, "error": description},
            exc_info=True,
        )
        return QueryResult(
            case_id=case.id,
            language=case.language,
            config=config.name,
            retrieved=[],
            precision_at_5=0.0,
            recall_at_10=0.0,
            mrr=0.0,
            false_positives_at_5=0,
            error=description,
        )


async def run_config(
    cases: list[GoldenCase],
    config: EvalConfig,
    *,
    search_service: ScriptureSearchService,
    embed: EmbedFn,
    expander: Expander | None,
    translation_override: str | None = None,
) -> list[QueryResult]:
    """Run every case in ``cases`` through one config, in order.

    Raises ``EmptyVerseTopicsError`` before running any case when ``config``
    is topic-boosted and ``verse_topics`` is empty for any resolved translation
    used by a topic-bearing case. Each translation is checked once, deliberately outside
    ``run_query``'s per-query fail-open ``try/except``, so it aborts the
    whole run instead of being swallowed and scored as zero (BITB-104).
    """
    if config.use_topic_boost:
        translations = {
            translation_override or resolve_translation(case.translation, case.language)
            for case in cases
            if detect_topics(case.query, case.language)
        }
        missing = [
            translation
            for translation in sorted(translations)
            if not await search_service.has_verse_topics(translation)
        ]
        if missing:
            raise EmptyVerseTopicsError(
                f"config {config.name!r} applies topic boosting, but verse_topics is empty for "
                f"translation(s) {missing} — run scripts/populate_verse_topics.py against each "
                "corpus first. Refusing to report unboosted numbers under a boosted config name."
            )
    return [
        await run_query(
            case,
            config,
            search_service=search_service,
            embed=embed,
            expander=expander,
            translation_override=translation_override,
        )
        for case in cases
    ]


def resolve_configs(
    config_names: Sequence[str],
    topic_boost_factors: Sequence[float] | None = None,
) -> list[EvalConfig]:
    """Look up ``config_names`` in ``EVAL_CONFIGS``.

    When ``topic_boost_factors`` is given, each topic-boosted config is
    expanded into one copy per factor (``EvalConfig`` is frozen, so
    ``dataclasses.replace`` is used), named ``f"{name}@{factor:g}"`` — one
    run then produces one report row per point on the sweep curve (BITB-104).
    Non-boosted configs are never duplicated, since a boost factor doesn't
    apply to them.
    """
    resolved: list[EvalConfig] = []
    for name in config_names:
        config = EVAL_CONFIGS[name]
        if topic_boost_factors and config.use_topic_boost:
            for factor in topic_boost_factors:
                resolved.append(
                    replace(config, name=f"{name}@{factor:g}", topic_boost_factor=factor)
                )
        else:
            resolved.append(config)
    return resolved


async def run_eval(
    cases: list[GoldenCase],
    config_names: Sequence[str],
    *,
    session=None,
    embedding_provider: EmbeddingProvider | None = None,
    llm_provider: LLMProvider | None = None,
    translation_override: str | None = None,
    topic_boost_factors: Sequence[float] | None = None,
) -> RunResult:
    """Run ``cases`` through every named config in ``config_names``.

    When ``session``/``embedding_provider``/``llm_provider`` are not supplied,
    bootstraps them standalone (outside the FastAPI app), the same pattern
    ``scripts/migrations/run_migrations.py`` uses. Read-only — no commits are
    ever made on the session.

    ``translation_override``: see ``run_query``'s docstring (BITB-107) — set
    this for a corpus that only contains one translation (e.g. `eval-smoke`'s
    single-book, single-translation CI seed) so every case queries that
    translation instead of each case's/language's normal resolved default.

    ``topic_boost_factors``: sweep ``topic_boost_factor`` across these values
    for any topic-boosted config in ``config_names`` (see ``resolve_configs``).
    """
    configs = resolve_configs(config_names, topic_boost_factors)

    owns_session = session is None
    if session is None:
        session = async_session_factory()
    if embedding_provider is None:
        embedding_provider = create_embedding_provider(settings)
    if llm_provider is None and any(c.use_expansion for c in configs):
        llm_provider = create_llm_provider(settings)

    try:
        search_service = ScriptureSearchService(session, embedding_provider)

        async def embed(text: str) -> list[float]:
            response = await embedding_provider.embed(text)
            return response.embedding

        expander: Expander | None = None
        if llm_provider is not None:
            chat_service = ChatService(session, llm_provider, embedding_provider)
            expander = ChatServiceExpander(chat_service)

        query_results: list[QueryResult] = []
        for config in configs:
            query_results.extend(
                await run_config(
                    cases,
                    config,
                    search_service=search_service,
                    embed=embed,
                    expander=expander,
                    translation_override=translation_override,
                )
            )

        return RunResult(configs=[c.name for c in configs], query_results=query_results)
    finally:
        if owns_session:
            await session.close()
