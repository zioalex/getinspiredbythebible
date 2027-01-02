"""
Application configuration using Pydantic Settings.
Supports environment variables and .env files.
"""

import ipaddress
import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode

ML_FAILOVER_STAGES = ("openai_moderation", "azure")
DEFAULT_ML_FAILOVER_CHAIN = ("openai_moderation",)


def parse_ml_failover_chain(raw: str) -> list[str]:
    """Parse CONTENT_SAFETY_ML_FAILOVER_CHAIN: trim, lowercase, de-dupe (order kept).

    Raises ValueError on an unknown entry so a typo fails at startup, not mid-incident.
    """
    if not raw.strip():
        # Empty (e.g. an unset Terraform/env template var) = default; disable the failover
        # with CONTENT_SAFETY_ML_FAILOVER_ENABLED=false instead.
        return list(DEFAULT_ML_FAILOVER_CHAIN)
    chain: list[str] = []
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in ML_FAILOVER_STAGES:
            raise ValueError(
                f"Unknown content_safety_ml_failover_chain entry {name!r}; "
                f"allowed: {', '.join(ML_FAILOVER_STAGES)}"
            )
        if name not in chain:
            chain.append(name)
    return chain


IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

# Cloudflare published ranges. Source: https://www.cloudflare.com/ips/
# Copied 2026-11-11. Cloudflare-ness is decided by THIS constant; trust is decided
# by the ``trusted_proxy_cidrs`` setting (whose default includes these ranges).
CLOUDFLARE_CIDRS: tuple[str, ...] = (
    # IPv4
    "173.245.48.0/20",
    "103.21.244.0/22",
    "103.22.200.0/22",
    "103.31.4.0/22",
    "141.101.64.0/18",
    "108.162.192.0/18",
    "190.93.240.0/20",
    "188.114.96.0/20",
    "197.234.240.0/22",
    "198.41.128.0/17",
    "162.158.0.0/15",
    "104.16.0.0/13",
    "104.24.0.0/14",
    "172.64.0.0/13",
    "131.0.72.0/22",
    # IPv6
    "2400:cb00::/32",
    "2606:4700::/32",
    "2803:f800::/32",
    "2405:b500::/32",
    "2405:8100::/32",
    "2a06:98c0::/29",
    "2c0f:f248::/32",
)

# Loopback, RFC 1918, CGNAT (Container Apps ingress hop), IPv6 ULA.
INTERNAL_PROXY_CIDRS: tuple[str, ...] = (
    "127.0.0.0/8",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "100.64.0.0/10",
    "fc00::/7",
)

DEFAULT_TRUSTED_PROXY_CIDRS = ",".join(INTERNAL_PROXY_CIDRS + CLOUDFLARE_CIDRS)


def parse_cidrs(value: str) -> tuple[IPNetwork, ...]:
    """Parse a comma-separated CIDR list; raises ValueError on an invalid entry."""
    return tuple(
        ipaddress.ip_network(c.strip(), strict=False) for c in value.split(",") if c.strip()
    )


# BITB-391: categories whose OpenAI Moderation threshold may be overridden. Duplicated from
# providers.openai_moderation.TUNABLE_CATEGORIES (importing it here would be circular:
# providers/__init__ imports config); a test asserts the two sets are equal.
_OPENAI_TUNABLE_CATEGORIES = frozenset(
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


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    app_name: str = "Vox Quieta"
    app_version: str = "0.1.0"
    debug: bool = False  # Set DEBUG=true in .env for development

    # LLM Configuration
    llm_provider: Literal["ollama", "claude", "openrouter"] = "ollama"
    llm_model: str = "llama3:8b"
    # Ollama-only model (BITB-311). Used when LLM_MODEL is unset; lets Compose supply the
    # local Ollama default without making LLM_MODEL look operator-set for Claude.
    ollama_llm_model: str | None = None
    llm_temperature: float = 0.7
    llm_max_tokens: int = 1024

    # Ollama Settings
    ollama_host: str = "http://localhost:11434"

    # Claude Settings
    anthropic_api_key: str | None = None

    # OpenAI Settings
    openai_api_key: str | None = None

    # OpenRouter Settings (OpenAI-compatible API with free models)
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # Primary: paid Llama 3.3 70B (the :free tier was removed by OpenRouter).
    # Cross-provider fallback: paid Gemma 4 31B (Google) — ZDR-compatible,
    # verified for biblical Q&A across EN/DE/IT (BITB-155).
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct"
    # Fallback models (comma-separated) - used when primary model is rate limited
    # Default: Gemma 4 31b on a different provider, so a Meta-side outage still fails over
    openrouter_fallback_models: str = "google/gemma-4-31b-it"
    # Allow automatic fallback to other providers/models
    openrouter_allow_fallbacks: bool = True
    # Preferred minimum throughput (tokens/sec at p50) for provider selection.
    # Providers below this threshold are deprioritized in favour of faster ones,
    # including paid fallbacks. Set to 0 to disable throughput-based routing.
    openrouter_preferred_min_throughput_p50: int = 50
    # Language-specific model overrides (comma-separated lang=model pairs)
    # Routes requests in unsupported languages to a model that handles them better
    # Example: "ar=qwen/qwen-2.5-72b-instruct,zh=qwen/qwen-2.5-72b-instruct"
    language_model_overrides: str = "ar=qwen/qwen-2.5-72b-instruct"

    # Embedding Configuration
    embedding_provider: Literal["ollama", "openai", "openrouter", "azure_openai"] = "ollama"
    embedding_model: str = "mxbai-embed-large"  # Multilingual model (100+ languages)
    embedding_dimensions: int = 1024  # mxbai-embed-large dimension (was 768 for nomic)

    # Embedding resilience (BITB-143 Phase 2). Mirrors the circuit-breaker/timeout
    # pattern already used for OpenRouter (providers/openrouter.py) and Llama Guard
    # (providers/llama_guard.py), applied to the embedding call path via
    # providers/embedding_resilience.py::ResilientEmbeddingProvider.
    embedding_request_timeout: float = 15.0  # Seconds before an embed() call is abandoned
    embedding_breaker_failure_threshold: int = 5  # Consecutive failures before the breaker opens
    embedding_breaker_cooldown_seconds: float = 30.0  # Time before a half-open probe is allowed
    embedding_retry_max_attempts: int = 2  # Total attempts (including the first) per embed call
    embedding_retry_base_delay_seconds: float = 0.5  # Base for jittered exponential backoff

    # Embedding cache (BITB-143 Phase 2). In-process only - no Redis or other
    # shared cache exists anywhere in this stack, so a hit on one replica does
    # not help another. See providers/embedding_cache.py::CachingEmbeddingProvider.
    embedding_cache_enabled: bool = True
    embedding_cache_max_size: int = 1024  # Entries; hot-query working set is small
    embedding_cache_ttl_seconds: float = 3600.0  # 1h - mainly a memory/staleness bound

    # Azure OpenAI Settings (optional - for Azure deployment)
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_embedding_deployment: str = "text-embedding-3-small"

    # Database - MUST be configured via DATABASE_URL environment variable
    # Default is a non-functional placeholder to prevent accidental use of hardcoded credentials
    database_url: str = (
        "postgresql://CONFIGURE_ME:CONFIGURE_ME@localhost:5432/bibledb"  # pragma: allowlist secret
    )

    # Async SQLAlchemy connection pool. Replaces the previous NullPool (no pooling):
    # a bounded pool removes per-request connect/TLS overhead and caps the number of
    # concurrent backends well under the PostgreSQL server's max_connections for a
    # single API worker. db_pool_size + db_max_overflow is the hard ceiling on backends.
    db_pool_size: int = 10
    db_max_overflow: int = 10  # burst capacity above pool_size
    db_pool_timeout: int = 30  # seconds to wait for a free connection before erroring
    db_pool_recycle: int = 1800  # recycle a connection after 30 min (avoid stale/idle drops)
    # Per-query ceilings so a slow/hung backend fails fast and *visibly* (raises ->
    # logged + metric + retried) instead of holding a pooled connection until
    # db_pool_timeout (30s) and cascading into pool exhaustion. Sizing: normal queries
    # run <100ms (slow_query_threshold_ms); the p95 *saturation* SLOs are 1s (verse
    # reads, BITB-041) and 2s (semantic search, BITB-056). These ceilings sit ~4x above
    # the 2s saturation line — high enough never to cancel a legitimately slow query
    # even during a concurrency spike (~8x baseline at conc 64), low enough to free the
    # connection well before the 30s pool timeout. statement_timeout (server) is set
    # below command_timeout (client) so Postgres cancels first and asyncpg surfaces a
    # clean "canceling statement due to statement timeout" error instead of a raw
    # socket timeout.
    db_command_timeout: int = 10  # asyncpg client-side per-query timeout (seconds)
    db_statement_timeout_ms: int = 8000  # server-side statement_timeout (milliseconds)

    # Chat Settings
    max_context_verses: int = 10  # Max verses to include in context
    # BITB-178: surrounding-verse context for referenced verses. A direct lookup of
    # "Luke 1:79" otherwise fetches only that verse, whose opening pronoun refers back to
    # 1:78 -- so the model guessed the referent. When a verse reference is in the message
    # (or, on a reference-less follow-up, in recent history), the prompt also carries the
    # verses around it. Prompt-only: never added to the scripture_context sent to clients.
    passage_context_enabled: bool = True
    passage_context_verses_before: int = 4  # verses before the first referenced verse
    passage_context_verses_after: int = 2  # verses after the last referenced verse
    passage_context_max_references: int = 2  # references expanded per turn (bounds extra queries)
    passage_context_history_lookback: int = 4  # history messages scanned; 0 disables carry-over
    # BITB-401: when the user questions the previous answer ("are you sure?", in any of the 11
    # languages), append a per-turn note to the prompt's final user message telling the model to
    # re-read the passage, decide on the text and name the deciding verse. Prompt-only.
    challenge_turn_guidance_enabled: bool = True
    max_conversation_history: int = 10  # Max messages to keep in context
    # BITB-296: per-entry cap on client-supplied history content (truncated, not rejected).
    max_history_message_length: int = 8000
    # BITB-058: fail closed when a scripture-seeking request cannot be grounded in any
    # verse (hard retrieval failure OR zero results). Rather than answer without
    # scripture — which undercuts a Bible-grounded product — return a localized
    # "try again" message. Greetings / off-topic / GENERAL chit-chat are exempt so we
    # never nag when no citation was expected.
    require_scripture_grounding: bool = True

    # Query Expansion Settings
    query_expansion_enabled: bool = (
        True  # BITB-043: enabled (improved theme-focused expansion, BITB-050)
    )

    # Hybrid Search Settings
    hybrid_search_enabled: bool = True  # BITB-043: enabled (semantic + FTS keyword, no LLM cost)
    hybrid_search_semantic_weight: float = 0.7
    hybrid_search_keyword_weight: float = 0.3
    # BITB-403: build the keyword query from content words (stop-words removed, plus
    # the query-expansion terms) OR-joined, instead of plainto_tsquery over the raw
    # message (which ANDs every word, so questions scored 0). False restores the old path.
    hybrid_keyword_or_query_enabled: bool = True
    # Size of the HNSW ANN candidate pool fetched per query embedding before
    # threshold + hybrid re-ranking. Keeps vector search index-backed (the index
    # only accelerates `ORDER BY embedding <=> q LIMIT k`) instead of a full scan.
    vector_candidate_pool: int = 100
    # HNSW query-time exploration depth (hnsw.ef_search). MUST be >= vector_candidate_pool,
    # otherwise the ANN cannot return a full candidate pool and recall is silently capped
    # (pgvector default is 40; migration 002 set 80 — below the pool of 100). The runtime
    # source of truth is the connection pool, which applies this per session on connect
    # (api/scripture/database.py); migration 007 also tries to set the DB-wide default via
    # `ALTER DATABASE ... SET hnsw.ef_search`, but that is best-effort (the managed-Postgres
    # app role lacks the privilege), so the per-session SET is what the search path relies on.
    hnsw_ef_search: int = 120

    # Topic Boosting Settings
    topic_boosting_enabled: bool = False  # Feature flag for topic-based search boosting
    topic_boost_factor: float = 0.2  # 20% boost per matching topic

    # Email Settings (SMTP2GO HTTP API)
    smtp2go_enabled: bool = False  # Set to True to enable email notifications
    smtp2go_api_key: str | None = None  # SMTP2GO API key
    smtp2go_sender_email: str = "noreply@voxquieta.org"
    smtp2go_sender_name: str = "Vox Quieta"
    contact_notification_email: str = "support@voxquieta.org"
    # Recipient for the weekly activity digest (kept separate from the
    # contact-form recipient so the two can be retargeted independently).
    weekly_report_recipient: str = "support@voxquieta.org"

    # Production frontend URL (used for CORS, access audit, and Referer headers)
    # Change this when migrating to a new domain.
    production_frontend_url: str = "https://voxquieta.org"

    # CORS Settings
    # Comma-separated list of allowed origins (in addition to production_frontend_url; localhost only if debug/cors_allow_localhost)
    # Example: "https://myapp.azurecontainerapps.io,https://example.com"
    cors_origins: str = ""
    # Allow http://localhost / 127.0.0.1 :3000/:3001 origins (dev/CI only, BITB-307).
    # Also implied by DEBUG=true. Must stay false in production.
    cors_allow_localhost: bool = False

    # Logging
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL

    # Health Checks
    health_check_timeout: int = (
        15  # Timeout for dependency checks in seconds (longer for free APIs)
    )
    # Readiness probe checks ONLY the database and must answer well within the
    # platform readiness-probe deadline (deployment/main.tf readiness_probe.timeout,
    # currently 5s), so it uses a short timeout independent of the 15s budget the
    # comprehensive /health endpoint allows for slow free-tier inference providers.
    readiness_check_timeout: int = 3
    memory_warning_threshold_mb: int = 512  # Memory usage warning threshold

    # Security Settings
    max_message_length: int = 500  # Max characters per chat message
    # BITB-296: request body cap enforced by BodySizeLimitMiddleware (413 above it).
    max_request_body_bytes: int = 1_048_576
    rate_limit_enabled: bool = True
    # BITB-061: "postgres" shares counters across replicas and survives
    # restarts/deploys (the whole point of this setting); "memory" is the
    # legacy in-process behavior, kept reachable for tests and local dev
    # without a database.
    rate_limit_backend: Literal["postgres", "memory"] = "postgres"
    rate_limit_requests_per_minute: int = 20  # Per IP address
    rate_limit_requests_per_session_minute: int = 10  # Per session per minute
    rate_limit_session_max_requests: int = 10  # Lifetime max per session (encourages breaks)
    rate_limit_session_ttl_seconds: int = (
        3600  # Retain a session's lifetime counter for this long after its last request
    )
    # BITB-298: IP-only per-scope limits (requests per IP per minute) for endpoints that cost
    # money or call third parties. Independent of the chat limits above.
    rate_limit_search_per_minute: int = 30
    rate_limit_feedback_per_minute: int = 20
    chat_finalize_rate_limit_per_minute: int = 10  # POST /chat/finalize per IP (BITB-320)
    # BITB-482: paid calls per minute, all callers together, from endpoints without Turnstile
    # (/scripture/search and /chat/finalize). 0 switches those paid calls off.
    rate_limit_open_paid_per_minute: int = Field(default=60, ge=0)
    rate_limit_contact_per_minute: int = 3
    rate_limit_church_per_minute: int = 6
    rate_limit_telemetry_per_minute: int = (
        60  # POST /api/v1/client-errors and /client-events per IP (BITB-310)
    )
    content_filter_enabled: bool = True
    content_filter_block_profanity: bool = True
    content_filter_block_spam: bool = True
    content_filter_max_repeated_chars: int = 5  # Block excessive repeated chars
    content_filter_max_urls: int = 0  # Block URLs (0 = no URLs allowed)
    content_filter_intent_detection: bool = True  # Pre-LLM intent classification
    security_log_violations: bool = True  # Log security violations

    # BITB-078: on a first-turn message too short/vague to know what the person
    # needs, ask one clarifying question instead of generating a full answer on a
    # guess. Off by default — ship dark, watch the chat.clarification.requested
    # metric and the "NEEDS_CLARIFICATION" intent rate in logs, then enable once
    # over-asking risk is confirmed low (a clarifying question on an already-clear
    # message reads as the app not listening, which is worse than the status quo).
    chat_clarification_enabled: bool = False

    # BITB-080: after a normal answer, offer 2-3 one-tap follow-up questions in
    # the user's own voice. Off by default for the same reason as BITB-078 --
    # generic suggestions ("Tell me more") are worse than none, so this ships
    # dark until real output has been reviewed.
    chat_follow_ups_enabled: bool = False

    # BITB-151: on a COMFORT/GUIDANCE turn in a locale with a registered pastoral
    # note (currently only "it"), append a short register addendum tuning warmth
    # -- never verse content. Off by default for the same reason as BITB-078/080:
    # ships dark until the Italian sample pack has been reviewed by a native
    # speaker and the it-vs-en/de negative-feedback baseline is in hand.
    chat_cultural_tone_enabled: bool = False

    # Verse grounding (post-generation scripture fidelity)
    verse_grounding_enabled: bool = True  # Correct fabricated/mismatched inline verse quotes
    # BITB-054: how to handle an inline-quoted citation that cannot be resolved to any
    # canonical DB text (translation not loaded/partial, or the reference is invalid).
    #   keep   — leave the model's text untouched (a Correction is still recorded).
    #   strip  — remove the invented quotation, keeping the reference and surrounding prose.
    #            Under strip and notice a quote is kept only when its sentence fits a
    #            closed "with <ref> in mind, you can pray:" shape (BITB-523); other
    #            wordings, however natural, are treated as above.
    #   notice — replace the invented quotation with a short localized message
    #            ("this verse isn't available in <language> yet").
    # Default "strip": per BITB-054 analysis, leaving an unverifiable, possibly
    # hallucinated quotation untouched is not least-user-harm even though it was the
    # historical default (grounding_strip_unresolved=False) — stripping the
    # unverifiable text while keeping the reference is the safer default.
    grounding_unresolved_behavior: Literal["keep", "strip", "notice"] = "strip"
    # BITB-053: ground unquoted/paraphrased verse citations — the LLM presenting a
    # verse as plain prose without quotation marks, which pass 1 (quoted-span
    # grounding) can never see.
    #   off    — pass 2 does not run.
    #   detect — classify every response and count detections
    #            (chat.verse_grounding.paraphrase_detections, applied=false) but
    #            never edit the text. Zero user-visible effect.
    #   append — additionally append the canonical verse text in quotes right
    #            after the reference, so the user sees the real wording.
    # Default "detect": the append is additive (injects verse text into the
    # user-facing reply), so it must earn its way in with data. Run detect on all
    # traffic first, then follow docs/HOW-TO-ROLLOUT-PARAPHRASE-GROUNDING.md to
    # decide whether the detection rate and sampled precision justify "append".
    grounding_paraphrases_mode: Literal["off", "detect", "append"] = "detect"

    # Performance Monitoring
    slow_query_threshold_ms: int = 100  # Log queries slower than this (milliseconds)
    verse_query_timeout_s: float = 10.0  # Max seconds for a verse/chapter DB query before 504

    # Cloudflare Turnstile (Bot Protection)
    # Get keys from: https://dash.cloudflare.com/?to=/:account/turnstile
    turnstile_enabled: bool = False  # Enable Turnstile verification
    turnstile_secret_key: str | None = None  # Server-side secret key
    turnstile_site_key: str | None = None  # Client-side site key (for /config endpoint)
    # Skip verification for these paths (prefix match).
    # Health probes, docs, and info endpoints don't go through the frontend
    # Turnstile widget and must work without a token.
    turnstile_skip_paths: str = "/health,/docs,/redoc,/openapi.json,/config,/,/api/v1/client-errors"

    # Trusted reverse-proxy networks (comma-separated CIDRs) used to resolve the real
    # client IP from the forwarded-for chain (BITB-297). Default: loopback + private ranges +
    # Cloudflare. See utils/client_ip.py and docs/SECURITY.md.
    trusted_proxy_cidrs: str = DEFAULT_TRUSTED_PROXY_CIDRS
    # Development: Use Cloudflare test keys for local testing
    # Test secret: 1x0000000000000000000000000000000AA (always passes)
    # Test secret: 2x0000000000000000000000000000000AA (always fails)
    # Test secret: 3x0000000000000000000000000000000AA (forces interactive challenge)

    # Synthetic monitor probe — shared secret that lets an authorized
    # server-to-server probe bypass Turnstile and rate limits via the
    # X-Monitor-Probe-Secret header. Leave None/empty to disable bypass.
    monitor_probe_secret: str | None = None
    # Separate, rotatable secret for the browser smoke test (BITB-064). Kept
    # distinct from monitor_probe_secret so a leak (it transits a real, if
    # ephemeral, CI browser) is revocable without disturbing the server-to-server
    # probes. Same X-Monitor-Probe-Secret header; leave None/empty to disable.
    smoke_probe_secret: str | None = None

    # Client-side error reporting (BITB-066). The frontend POSTs JS/render/API
    # errors to /api/v1/client-errors; the endpoint records a metric so a spike
    # (e.g. a browser-only outage) alerts. Cap the free-text detail to bound
    # log/metric size and abuse.
    client_error_reporting_enabled: bool = True
    # BITB-119: Read-aloud (on-device TTS) feature flag, published via GET /config.
    tts_enabled: bool = True
    client_error_max_detail_chars: int = 500

    # Azure Content Safety Settings
    azure_content_safety_enabled: bool = False  # Enable Azure Content Safety API
    azure_content_safety_endpoint: str | None = None  # Azure endpoint URL
    azure_content_safety_key: str | None = None  # Azure API key
    azure_content_safety_threshold: int = 4  # Severity 0-6, block >= threshold
    azure_content_safety_timeout: float = 3  # Seconds per SDK call (BITB-292)

    # Content Safety Mode
    # Content safety pipeline mode:
    #   keyword_only — Stage 1 (directed harm + hate speech keywords) +
    #                  Stage 2 (OpenAI Moderation API, ~100-150ms, free).
    #                  Recommended production setting: context-aware, no false positives.
    #   ml_only      — Stage 1 + Stage 2 (Llama Guard 3 via OpenRouter, ~270ms overhead).
    #                  Best balance of accuracy and cost (free tier available).
    #   hybrid       — Stage 1 + Stage 2 (OpenAI Moderation) + Stage 3 (Azure Content Safety).
    #                  Maximum accuracy, requires Azure Content Safety resource.
    content_safety_enabled: bool = True  # Master switch (matches Terraform prod default)
    content_safety_mode: Literal["keyword_only", "hybrid", "ml_only"] = "ml_only"

    # Second LLM opinion for ambiguous fallback cases (BITB-185 v2). When ML moderation is
    # down and the keyword fallback sees BOTH self-harm and violence keywords (outside the
    # self-harm phrase), the main chat LLM_PROVIDER classifies SELF_HARM / HARM_TO_OTHERS /
    # BOTH / NEITHER. Disabled, timeout, error or BOTH -> crisis-resources block.
    content_safety_second_opinion_enabled: bool = True
    content_safety_second_opinion_timeout: float = 3.0  # Seconds

    # Llama Guard Settings
    # Note: These settings only apply when content_safety_mode is ml_only.
    llama_guard_threshold: float = 0.5  # Unused (binary safe/unsafe output), kept for consistency
    # Primary-model timeout (seconds). A 2026-07 100-sample production benchmark measured
    # primary p50/p95/p99 ~338/1450/2341ms, so 3s comfortably covers normal latency while
    # capping how long a hung/slow primary call blocks the chat request before the secondary
    # model (providers/llama_guard.py, settings.llama_guard_secondary_timeout) is tried.
    # Previously 10s — combined with the secondary's own timeout, worst case could reach ~20s
    # on a single chat message, which is too slow for a synchronous pre-generation safety check.
    llama_guard_timeout: int = 3  # LLM inference timeout (seconds)
    # BITB-289 slice 1 — all values below are PROVISIONAL pending the fresh production
    # benchmark (BITB-289 AC1, owner step); final values come from measured p99.
    # Secondary-model timeout (seconds); previously the hard-coded
    # LlamaGuardProvider.SECONDARY_TIMEOUT_SECONDS.
    llama_guard_secondary_timeout: float = Field(default=5.0, gt=0)
    # Hard overall cap (seconds) for primary + retry jitter + secondary. Equals the previous
    # worst case (3s + 5s) so p95 is not worse than before.
    llama_guard_total_budget_seconds: float = Field(default=8.0, gt=0)
    # Uniform random delay 0..max (ms) before the secondary retry, applied only if the
    # remaining budget still leaves a useful secondary window.
    llama_guard_retry_jitter_max_ms: int = Field(default=250, ge=0)
    # Circuit breaker: trip after N consecutive failures; base cooldown, doubling on each
    # consecutive failed half-open probe up to the max; success resets to the base.
    llama_guard_breaker_failure_threshold: int = Field(default=5, ge=1)
    llama_guard_breaker_cooldown_seconds: float = Field(default=10.0, gt=0)
    llama_guard_breaker_max_cooldown_seconds: float = Field(default=60.0, gt=0)

    # OpenAI Moderation Settings
    # Used as Stage 2 in keyword_only and hybrid modes (ml_only uses Llama Guard instead).
    # Free, no rate limits, ~100-150ms. Endpoint: https://api.openai.com/v1/moderations
    # Requires OPENAI_API_KEY. OpenRouter does not proxy /v1/moderations.
    openai_moderation_threshold: float = 0.5  # Block if score >= threshold
    # BITB-391: per-category override of ``openai_moderation_threshold``; empty = current
    # behaviour (one global threshold). Env var is JSON, e.g.
    # OPENAI_MODERATION_CATEGORY_THRESHOLDS='{"harassment/threatening": 0.3}'.
    openai_moderation_category_thresholds: Annotated[dict[str, float], NoDecode] = Field(
        default_factory=dict
    )
    openai_moderation_timeout: int = 3  # Seconds before fail-open fallback
    # BITB-272: in ml_only, fail over to OpenAI Moderation (free, different provider) when
    # Llama Guard (primary + secondary, both via OpenRouter) fails or is unconfigured, BEFORE
    # the context-blind keyword fallback. No-op without OPENAI_API_KEY. ml_only only.
    content_safety_ml_failover_enabled: bool = True
    # BITB-292: ordered ML failover chain for ml_only (comma-separated). Allowed entries:
    # ``openai_moderation`` (needs OPENAI_API_KEY) and ``azure`` (needs
    # AZURE_CONTENT_SAFETY_ENABLED + endpoint + key). Hops that are not configured are skipped;
    # the keyword fallback runs only when every configured hop failed. Default = BITB-272
    # behaviour. ``content_safety_ml_failover_enabled`` stays the master switch.
    content_safety_ml_failover_chain: str = "openai_moderation"

    # Blocked-message sample capture (for filter tuning).
    # Stores a privacy-minimal record of messages the safety system blocked:
    # truncated text, stage/categories, hashed session id, TTL-bounded.
    # Default off — operators opt in per environment so tests and local dev
    # don't accidentally write capture rows.
    blocked_sample_capture_enabled: bool = False
    blocked_sample_retention_days: int = 30
    blocked_sample_max_chars: int = 500

    # Feedback / contact-form retention (BITB-329). Ages count from created_at and are never
    # refreshed. The privacy policy (11 languages) quotes these numbers; a test ties them.
    # Free text (user_message, assistant_response, comment) is NULLed after the text window;
    # the rest of a feedback row, and contact submissions, are deleted after the row window.
    feedback_text_retention_days: int = 30
    feedback_retention_days: int = 90
    contact_retention_days: int = 90

    # Retrieval-miss insights (BITB-256). Stores only derived signals (topics,
    # language, translation, scores, verse refs) for turns where retrieval came
    # back empty/weak or the reply cited verses outside the retrieved context.
    # Never stores message text. Default off -- operators opt in per environment.
    retrieval_miss_capture_enabled: bool = False
    retrieval_miss_retention_days: int = 90  # fixed from first sight, not refreshed
    # Explicit low_score threshold; when None the per-model table below is used.
    retrieval_miss_low_score_threshold: float | None = None
    # PROVISIONAL placeholders keyed '{embedding model}:{hybrid|semantic}' (or just
    # '{model}'), to be replaced by the p10 of top-1 scores of correct hits in the
    # BITB-139 golden set: python scripts/run_search_eval.py --run --config hybrid
    # --score-distribution. Not yet measured (no embeddings DB in the sandbox).
    retrieval_miss_low_score_thresholds: Annotated[dict[str, float], NoDecode] = {
        "mxbai-embed-large:hybrid": 0.50,
        "text-embedding-3-small:hybrid": 0.45,
        "mxbai-embed-large:semantic": 0.55,
        "text-embedding-3-small:semantic": 0.50,
    }

    @field_validator("content_safety_ml_failover_chain")
    @classmethod
    def normalize_ml_failover_chain(cls, v: str) -> str:
        """Validate + canonicalize the chain (trim, lowercase, de-dupe); unknown entry fails."""
        return ",".join(parse_ml_failover_chain(v))

    @property
    def ml_failover_chain(self) -> list[str]:
        """Parsed ordered ML failover chain (BITB-292)."""
        return parse_ml_failover_chain(self.content_safety_ml_failover_chain)

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def validate_trusted_proxy_cidrs(cls, v: str) -> str:
        try:
            networks = parse_cidrs(v)
        except ValueError as exc:
            raise ValueError(f"TRUSTED_PROXY_CIDRS contains an invalid CIDR: {exc}") from exc
        # Empty would resolve every request to the ingress address: one shared
        # rate-limit key and, on a private ingress, an open local-only gate.
        if not networks:
            raise ValueError("TRUSTED_PROXY_CIDRS must not be empty")
        for net in networks:
            if net.prefixlen < (8 if net.version == 4 else 7):
                raise ValueError(f"TRUSTED_PROXY_CIDRS entry {net} is too broad to trust")
        return v

    @field_validator("openai_moderation_category_thresholds", mode="before")
    @classmethod
    def validate_openai_category_thresholds(cls, v: object) -> object:
        """Parse the JSON env var and check keys/values (BITB-391)."""
        if isinstance(v, str):
            if not v.strip():
                return {}
            try:
                v = json.loads(v)
            except ValueError as exc:
                raise ValueError(
                    f"OPENAI_MODERATION_CATEGORY_THRESHOLDS is not valid JSON: {exc}"
                ) from exc
        if not isinstance(v, dict):
            raise ValueError("OPENAI_MODERATION_CATEGORY_THRESHOLDS must be a JSON object")
        for key, value in v.items():
            if key not in _OPENAI_TUNABLE_CATEGORIES:
                raise ValueError(
                    f"OPENAI_MODERATION_CATEGORY_THRESHOLDS: unknown category {key!r}; "
                    f"allowed: {sorted(_OPENAI_TUNABLE_CATEGORIES)}"
                )
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"OPENAI_MODERATION_CATEGORY_THRESHOLDS[{key!r}] must be a number")
            if not 0 < value <= 1:
                raise ValueError(
                    f"OPENAI_MODERATION_CATEGORY_THRESHOLDS[{key!r}]={value} "
                    "must satisfy 0 < v <= 1"
                )
        return {k: float(x) for k, x in v.items()}

    @field_validator("retrieval_miss_low_score_threshold", mode="before")
    @classmethod
    def blank_threshold_is_unset(cls, v: object) -> object:
        """An empty env var (RETRIEVAL_MISS_LOW_SCORE_THRESHOLD=) means 'not set'."""
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("retrieval_miss_low_score_thresholds", mode="before")
    @classmethod
    def blank_thresholds_use_default(cls, v: object) -> object:
        """An empty env var means 'use the shipped per-model defaults'."""
        if isinstance(v, str):
            # NoDecode: pydantic-settings hands us the raw env string (it would otherwise
            # raise on an empty value before any validator runs), so parse JSON here.
            if not v.strip():
                return cls.model_fields["retrieval_miss_low_score_thresholds"].default
            return json.loads(v)
        return v

    @field_validator("retrieval_miss_retention_days")
    @classmethod
    def retention_within_policy(cls, v: int) -> int:
        """The privacy policy promises retention of up to 90 days."""
        if not 1 <= v <= 90:
            raise ValueError("retrieval_miss_retention_days must be between 1 and 90")
        return v

    @model_validator(mode="before")
    @classmethod
    def blank_llm_models_are_unset(cls, data):
        """BITB-311: an empty/whitespace LLM_MODEL / OLLAMA_LLM_MODEL means "not set".

        Docker Compose passes ``LLM_MODEL=${LLM_MODEL:-}`` as an empty string. Dropping the
        key keeps it out of ``model_fields_set`` so provider defaults apply.
        """
        if isinstance(data, dict):
            data = dict(data)
            for key in ("llm_model", "ollama_llm_model"):
                value = data.get(key)
                if isinstance(value, str) and not value.strip():
                    del data[key]
        return data

    @model_validator(mode="after")
    def validate_feedback_retention(self) -> "Settings":
        """BITB-329: 1 <= text <= row <= 3650 (text can never outlive its row)."""
        if not 1 <= self.feedback_text_retention_days <= self.feedback_retention_days <= 3650:
            raise ValueError(
                "feedback retention must satisfy 1 <= FEEDBACK_TEXT_RETENTION_DAYS <= "
                "FEEDBACK_RETENTION_DAYS <= 3650"
            )
        if not 1 <= self.contact_retention_days <= 3650:
            raise ValueError("CONTACT_RETENTION_DAYS must be between 1 and 3650")
        return self

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Validate that database_url is not using placeholder value."""
        if "CONFIGURE_ME" in v:
            raise ValueError(
                "DATABASE_URL must be configured (currently set to placeholder value). "
                "Set the DATABASE_URL environment variable."
            )
        return v

    # BITB-107: scripts/create_azure_embeddings.py (L237-240) strips whitespace
    # from these same three env vars before constructing its Azure client, with
    # a comment noting Windows line-ending (\r\n) issues. Settings did not do
    # the same stripping — a trailing \r/\n surviving into an env var becomes
    # part of the HTTP header value httpx/h11 sends to Azure, which is illegal
    # and gets rejected at *send* time, surfacing as a bare
    # openai.APIConnectionError("Connection error.") with no status code and
    # no hint of the real cause. Stripping here covers every Settings()
    # construction path, not just the raw-client scripts.
    @field_validator("azure_openai_endpoint", "azure_openai_api_key", mode="before")
    @classmethod
    def strip_azure_credential_whitespace(cls, v: str | None) -> str | None:
        """Strip whitespace from the Azure endpoint/key; blank-after-strip -> None.

        These two fields are optional (str | None); normalizing an
        all-whitespace value to None lets validate_embedding_provider_keys'
        "required when embedding_provider=azure_openai" error fire cleanly
        instead of an empty string silently reaching the Azure SDK.
        """
        if not isinstance(v, str):
            return v
        stripped = v.strip()
        return stripped or None

    @field_validator("azure_embedding_deployment", mode="before")
    @classmethod
    def strip_azure_deployment_whitespace(cls, v: str) -> str:
        """Strip whitespace from the Azure deployment name. See BITB-107 note above."""
        if isinstance(v, str):
            return v.strip()
        return v

    @model_validator(mode="after")
    def validate_llama_guard_breaker_cooldowns(self) -> "Settings":
        """Backoff cap must not be below the base cooldown."""
        if (
            self.llama_guard_breaker_max_cooldown_seconds
            < self.llama_guard_breaker_cooldown_seconds
        ):
            raise ValueError(
                "llama_guard_breaker_max_cooldown_seconds must be >= "
                "llama_guard_breaker_cooldown_seconds"
            )
        return self

    @model_validator(mode="after")
    def validate_hnsw_ef_search(self) -> "Settings":
        """hnsw.ef_search must be >= the ANN candidate pool, else recall is silently capped."""
        if self.hnsw_ef_search < self.vector_candidate_pool:
            raise ValueError(
                f"hnsw_ef_search ({self.hnsw_ef_search}) must be >= vector_candidate_pool "
                f"({self.vector_candidate_pool}); a smaller ef_search caps the candidate pool "
                "the HNSW index can return and degrades search recall."
            )
        return self

    @model_validator(mode="after")
    def validate_llm_provider_keys(self) -> "Settings":
        """Validate LLM provider API keys."""
        if self.llm_provider == "claude" and self.anthropic_api_key is None:
            raise ValueError(
                "anthropic_api_key is required when llm_provider=claude. "
                "Set ANTHROPIC_API_KEY environment variable."
            )
        if self.llm_provider == "openrouter" and self.openrouter_api_key is None:
            raise ValueError(
                "openrouter_api_key is required when llm_provider=openrouter. "
                "Set OPENROUTER_API_KEY environment variable."
            )
        return self

    @model_validator(mode="after")
    def validate_embedding_provider_keys(self) -> "Settings":
        """Validate embedding provider API keys and configuration."""
        if self.embedding_provider == "openai" and self.openai_api_key is None:
            raise ValueError(
                "openai_api_key is required when embedding_provider=openai. "
                "Set OPENAI_API_KEY environment variable."
            )
        if self.embedding_provider == "azure_openai" and (
            self.azure_openai_endpoint is None or self.azure_openai_api_key is None
        ):
            raise ValueError(
                "azure_openai_endpoint and azure_openai_api_key are required "
                "when embedding_provider=azure_openai."
            )
        return self

    @model_validator(mode="after")
    def validate_embedding_dimensions(self) -> "Settings":
        """Validate embedding dimensions match the model/deployment requirements.

        Two independent checks, because embedding_provider=azure_openai uses a
        different name field (azure_embedding_deployment) than the other
        providers (embedding_model):

        - Ollama local models (mxbai-embed-large, nomic-embed-text) have fixed
          dimensions, checked against embedding_model below.
        - Azure OpenAI (BITB-107) is checked against a small table of known
          Azure embedding deployments' native dimensions, keyed by
          azure_embedding_deployment. This must stay a *separate* check keyed
          off a *different* field rather than folding into dimension_map below:
          embedding_model's default ('mxbai-embed-large') is Ollama-oriented and
          irrelevant to Azure — consulting it for azure_openai would raise a
          bogus "requires 1024 dimensions" error on a perfectly valid Azure
          config (see test_azure_openai_production_boot_config). An
          unrecognized/custom deployment name skips validation — same escape
          hatch as the Ollama unknown-model branch below: we can't know a
          custom deployment's native size, so we don't guess.
        """
        if self.embedding_provider == "azure_openai":
            azure_dimension_map = {
                "text-embedding-3-small": 1536,
                "text-embedding-3-large": 3072,
                "text-embedding-ada-002": 1536,
            }
            expected = azure_dimension_map.get(self.azure_embedding_deployment)
            if expected is not None and self.embedding_dimensions != expected:
                raise ValueError(
                    f"Embedding dimensions mismatch: Azure deployment "
                    f"{self.azure_embedding_deployment!r} is {expected} dimensions, but "
                    f"config has embedding_dimensions={self.embedding_dimensions}. Set the "
                    "EMBEDDING_DIMENSIONS environment variable to match the deployment."
                )
            return self
        dimension_map = {
            "mxbai-embed-large": 1024,
            "nomic-embed-text": 768,
        }
        if self.embedding_model in dimension_map:
            expected = dimension_map[self.embedding_model]
            if self.embedding_dimensions != expected:
                raise ValueError(
                    f"Embedding dimensions mismatch: {self.embedding_model} requires "
                    f"{expected} dimensions, but config has {self.embedding_dimensions}"
                )
        return self

    @model_validator(mode="after")
    def validate_turnstile_keys(self) -> "Settings":
        """Validate Turnstile configuration when enabled."""
        if self.turnstile_enabled:
            if self.turnstile_secret_key is None:
                raise ValueError(
                    "turnstile_secret_key is required when turnstile_enabled=true. "
                    "Set TURNSTILE_SECRET_KEY environment variable."
                )
            if self.turnstile_site_key is None:
                raise ValueError(
                    "turnstile_site_key is required when turnstile_enabled=true. "
                    "Set TURNSTILE_SITE_KEY environment variable."
                )
        return self

    @model_validator(mode="after")
    def validate_hybrid_weights(self) -> "Settings":
        """Ensure hybrid search weights sum to 1.0."""
        semantic = self.hybrid_search_semantic_weight
        keyword = self.hybrid_search_keyword_weight
        if not (0.0 <= semantic <= 1.0):
            raise ValueError(
                f"hybrid_search_semantic_weight must be between 0.0 and 1.0, got {semantic}"
            )
        if not (0.0 <= keyword <= 1.0):
            raise ValueError(
                f"hybrid_search_keyword_weight must be between 0.0 and 1.0, got {keyword}"
            )
        if abs((semantic + keyword) - 1.0) > 0.01:
            raise ValueError(
                f"Hybrid search weights must sum to 1.0, got "
                f"semantic={semantic}, keyword={keyword}, sum={semantic + keyword}"
            )
        return self

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Export singleton
settings = get_settings()
