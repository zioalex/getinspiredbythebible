"""
Vox Quieta API

Main FastAPI application entry point.
"""

import asyncio
import json
import os
import traceback as _traceback
from contextlib import asynccontextmanager
from typing import Literal

# Configure Azure Monitor (Application Insights) as early as possible.
# This ensures that all subsequent imports that might create meters/tracers
# are correctly bound to the Azure Monitor provider.
_appinsights_conn = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
_appinsights_initialized: bool = False
if _appinsights_conn:
    try:
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(
            connection_string=_appinsights_conn,
            # Scope to our app logger so Azure SDK internal logs are not exported
            logger_name="bible_app",
        )
        _appinsights_initialized = True
        # Note: We can't use our logger yet as it hasn't been set up
        print("Application Insights telemetry initialized")
    except Exception as e:
        # Print full traceback so container logs capture the root cause
        print(f"WARNING: Failed to configure Application Insights: {e}")
        print(_traceback.format_exc())

from fastapi import Depends, FastAPI, Request  # noqa: E402
from fastapi.exception_handlers import request_validation_exception_handler  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse, Response  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field  # noqa: E402

from config import settings  # noqa: E402
from middleware.access_audit import AccessAuditMiddleware  # noqa: E402
from middleware.body_size_limit import BodySizeLimitMiddleware  # noqa: E402
from middleware.correlation_id import CorrelationIDMiddleware  # noqa: E402
from providers import ProviderError, get_embedding_provider, get_llm_provider  # noqa: E402
from providers.factory import effective_llm_model  # noqa: E402
from routes import (  # noqa: E402
    admin_router,
    chat_router,
    church_router,
    crisis_router,
    feedback_router,
    health_router,
    scripture_router,
)
from scripture import check_db_connection, check_translation_coverage, close_db  # noqa: E402
from utils.client_ip import resolve_client_ip  # noqa: E402
from utils.local_only import require_local_access  # noqa: E402
from utils.logging_config import get_logger, setup_logging  # noqa: E402
from utils.metrics import (  # noqa: E402
    client_errors_counter,
    client_telemetry_rejected_counter,
    client_tts_events_counter,
    translation_data_missing_counter,
)
from utils.metrics import meter as _metrics_meter  # noqa: F401, E402
from utils.security import require_ip_rate_limit  # noqa: E402
from utils.tts_events import record_tts_event  # noqa: E402

# Configure logging before anything else
setup_logging()
logger = get_logger(__name__)


async def _check_translation_coverage_at_startup() -> None:
    """Warn loudly when a supported language's translation has no usable data (BITB-054).

    Best-effort: a failure here (e.g. DB not ready yet) must never block startup,
    so any exception is caught and logged rather than propagated.
    """
    try:
        from scripture.database import async_session_factory

        async with async_session_factory() as session:
            _coverage, unusable = await check_translation_coverage(session)

        for u in unusable:
            logger.warning(
                "Translation data missing: language=%s translation=%s problem=%s "
                "— this language will silently fail search/grounding until loaded",
                u.language,
                u.translation,
                u.problem,
                extra={
                    "language": u.language,
                    "translation": u.translation,
                    "problem": u.problem,
                },
            )
            translation_data_missing_counter.add(
                1,
                {"language": u.language, "translation": u.translation, "problem": u.problem},
            )
    except Exception as e:
        logger.warning("Translation coverage check failed at startup: %s", e)


async def _warm_ready_translations() -> None:
    """Populate the translation readiness cache from live DB coverage (best-effort).

    Lets default resolution skip a language default that has no verses/embeddings
    yet and fall back to the next ready translation. Any failure (e.g. DB not
    ready) is swallowed — resolution then uses the static default, no worse than
    before.
    """
    try:
        from scripture.coverage import refresh_ready_translations
        from scripture.database import async_session_factory

        async with async_session_factory() as session:
            await refresh_ready_translations(session)
    except Exception as e:
        logger.warning("Translation readiness warm-up failed: %s", e)


async def _readiness_refresh_loop() -> None:
    """Refresh the readiness cache periodically so a newly-seeded translation
    becomes usable without a redeploy."""
    from utils.translation_readiness import READY_TTL_SECONDS

    while True:
        try:
            await asyncio.sleep(READY_TTL_SECONDS)
            await _warm_ready_translations()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # never let the loop die on a transient error
            logger.warning("Translation readiness refresh loop error: %s", e)


TTL_PURGE_INTERVAL_SECONDS = 60 * 60


async def _purge_ttl_samples() -> None:
    """Best-effort TTL sweep: blocked-message, retrieval-miss, feedback and contact data."""
    try:
        from feedback.blocked_samples import purge_expired_blocked_samples

        deleted = await purge_expired_blocked_samples()
        if deleted:
            logger.info("Purged expired blocked-message samples", extra={"deleted": deleted})
    except Exception as e:
        logger.warning("Blocked-sample purge failed: %s", e)

    try:
        from feedback.retrieval_misses import purge_expired_retrieval_misses

        deleted = await purge_expired_retrieval_misses()
        if deleted:
            logger.info("Purged expired retrieval-miss samples", extra={"deleted": deleted})
    except Exception as e:
        logger.warning("Retrieval-miss purge failed: %s", e)

    try:
        from feedback.retention import purge_expired_feedback

        counts = await purge_expired_feedback()
        if any(counts.values()):
            logger.info("Applied feedback/contact retention", extra=counts)
    except Exception as e:
        logger.warning("Feedback retention sweep failed: %s", e)


async def _ttl_purge_loop() -> None:
    """Re-run the TTL purge hourly so expiry does not depend on a redeploy (BITB-256)."""
    while True:
        try:
            await asyncio.sleep(TTL_PURGE_INTERVAL_SECONDS)
            await _purge_ttl_samples()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # never let the loop die on a transient error
            logger.warning("TTL purge loop error: %s", e)


async def _cancel_background_tasks(*tasks: asyncio.Task) -> None:
    """Cancel long-running background loops and wait for them to unwind."""
    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Handles startup and shutdown tasks.
    """
    # Startup
    logger.info(
        "Starting application",
        extra={
            "app": settings.app_name,
            "version": settings.app_version,
            "debug": settings.debug,
        },
    )
    # Get the actual model being used based on provider
    llm_model = effective_llm_model(settings)

    logger.info(
        "LLM configuration",
        extra={
            "provider": settings.llm_provider,
            "model": llm_model,
            "temperature": settings.llm_temperature,
        },
    )
    logger.info(
        "Embedding configuration",
        extra={
            "provider": settings.embedding_provider,
            "model": settings.embedding_model,
            "dimensions": settings.embedding_dimensions,
        },
    )
    logger.info(
        "Email configuration",
        extra={
            "enabled": settings.smtp2go_enabled,
            "api_configured": bool(settings.smtp2go_api_key),
        },
    )
    logger.info(
        "Security configuration",
        extra={
            "rate_limit_enabled": settings.rate_limit_enabled,
            "rate_limit_per_minute": settings.rate_limit_requests_per_minute,
            "content_filter_enabled": settings.content_filter_enabled,
            "max_message_length": settings.max_message_length,
        },
    )

    from utils.content_safety import log_failover_config_warning

    log_failover_config_warning()

    # Fail fast if the database is unreachable: a replica that boots without a
    # DB passes liveness, receives traffic, and 500s every request. Crash-looping
    # instead lets Container Apps hold the deployment and roll back the revision.
    # (docs/audits/2026-07-adversarial-audit.md, finding E7)
    try:
        await check_db_connection()
        logger.info("Database connection verified")
    except Exception as e:
        logger.error("Database connection failed at startup", extra={"error": str(e)})
        raise

    await _check_translation_coverage_at_startup()
    await _warm_ready_translations()
    await _purge_ttl_samples()

    # Keep the readiness cache fresh so a translation seeded after boot becomes
    # usable without a redeploy.
    readiness_task = asyncio.create_task(_readiness_refresh_loop())
    purge_task = asyncio.create_task(_ttl_purge_loop())

    yield

    # Shutdown
    logger.info("Shutting down application")

    await _cancel_background_tasks(readiness_task, purge_task)

    await close_db()

    # Close provider HTTP clients
    try:
        logger.info("Cleaning up LLM provider")
        await get_llm_provider().close()
        logger.info("LLM provider cleanup complete")
    except Exception as e:
        logger.warning("Failed to clean up LLM provider: %s", e)

    try:
        logger.info("Cleaning up embedding provider")
        await get_embedding_provider().close()
        logger.info("Embedding provider cleanup complete")
    except Exception as e:
        logger.warning("Failed to clean up embedding provider: %s", e)

    logger.info("Provider cleanup complete")

    # Flush OpenTelemetry telemetry before container shuts down.
    # Without this, the batch exporter may lose pending spans/logs/metrics
    # when the container scales to zero.
    if _appinsights_initialized:
        try:
            logger.info("Flushing telemetry before shutdown...")
            from opentelemetry import metrics, trace  # type: ignore[attr-defined]
            from opentelemetry.sdk.metrics import MeterProvider
            from opentelemetry.sdk.trace import TracerProvider

            # Flush traces
            tp = trace.get_tracer_provider()
            if isinstance(tp, TracerProvider):
                tp.force_flush(timeout_millis=5000)

            # Flush metrics
            mp = metrics.get_meter_provider()
            if isinstance(mp, MeterProvider):
                mp.force_flush(timeout_millis=5000)

            logger.info("Telemetry flush complete")
        except Exception as e:
            logger.debug("Failed to flush telemetry: %s", e)


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
    A conversational AI that helps people find spiritual encouragement
    and relevant scripture based on their life situations.

    ## Features

    - **Chat**: Natural conversation with Bible-grounded responses
    - **Scripture Search**: Semantic search for relevant verses
    - **Verse Lookup**: Get specific verses with context

    ## LLM Providers

    The API supports multiple LLM backends:
    - **Ollama** (default): Self-hosted, local inference
    - **Claude**: Anthropic's Claude API
    - **OpenRouter**: Hosted open models via the OpenRouter aggregator
    """,
    lifespan=lifespan,
)


def _get_cors_origins() -> list[str]:
    """Build list of allowed CORS origins from settings.

    Localhost origins are development-only (BITB-307): they are included only when
    ``settings.debug`` is true or ``CORS_ALLOW_LOCALHOST=true`` is set.
    """
    origins: list[str] = []
    if settings.debug or settings.cors_allow_localhost:
        origins.extend(
            [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:3001",
                "http://127.0.0.1:3001",
            ]
        )
    # Production domain (configurable via PRODUCTION_FRONTEND_URL env var)
    origins.append(settings.production_frontend_url)
    # Add custom origins from environment variable (comma-separated)
    if settings.cors_origins:
        custom_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
        origins.extend(custom_origins)
    return origins


# Methods the API exposes to browsers (no PUT/DELETE/PATCH routes exist).
CORS_ALLOW_METHODS = ["GET", "POST", "OPTIONS"]
# Request headers the shipped clients send cross-origin (BITB-307): web `getHeaders()` in
# frontend/src/lib/api.ts (Content-Type, X-Turnstile-Token, X-Monitor-Probe-Secret) plus the
# correlation-id header read by CorrelationIDMiddleware. Accept-Language is CORS-safelisted but
# listed so a preflight naming it passes.
CORS_ALLOW_HEADERS = [
    "Content-Type",
    "Accept",
    "Accept-Language",
    "X-Turnstile-Token",
    "X-Monitor-Probe-Secret",
    "X-Request-ID",
]


def get_cors_middleware_kwargs() -> dict:
    """Keyword arguments for CORSMiddleware (shared with tests)."""
    return {
        "allow_origins": _get_cors_origins(),
        # No client sends cookies or HTTP auth; the session id travels in the body.
        "allow_credentials": False,
        "allow_methods": CORS_ALLOW_METHODS,
        "allow_headers": CORS_ALLOW_HEADERS,
    }


# Explicitly instrument the FastAPI app for Application Insights request tracing.
# configure_azure_monitor() replaces fastapi.FastAPI with an instrumented subclass,
# but our `from fastapi import FastAPI` already bound the original class. So the app
# created above is uninstrumented. instrument_app() adds the ASGI tracing middleware
# directly, giving us server requests, response times, and dependency tracking.
if _appinsights_initialized:
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
        logger.info("FastAPI request tracing instrumented")
    except Exception as e:
        logger.warning("Failed to instrument FastAPI app: %s", e)

# Request body size guard (BITB-296). Added BEFORE CORS = innermost of the user middlewares.
# None of CORS / CorrelationID / AccessAudit reads the request body, so an oversized body is
# still rejected before anything parses it, while the 413 keeps its CORS headers (a browser
# can read it instead of seeing an opaque network error), its X-Request-ID and an
# access-audit record.
app.add_middleware(BodySizeLimitMiddleware)

# CORS middleware for frontend
app.add_middleware(CORSMiddleware, **get_cors_middleware_kwargs())

# Correlation ID middleware for request tracing
# Added after CORS (executes before CORS in request chain due to middleware stack)
app.add_middleware(CorrelationIDMiddleware)

# Access audit middleware for monitoring unofficial API access
# Added last = executes first (outermost), sees all requests before other middleware
app.add_middleware(AccessAuditMiddleware)


# ==================== Routes ====================

app.include_router(chat_router, prefix="/api/v1")
app.include_router(church_router, prefix="/api/v1")
app.include_router(crisis_router, prefix="/api/v1")
app.include_router(feedback_router, prefix="/api/v1")
app.include_router(health_router)  # Health endpoints at root level
app.include_router(scripture_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")  # internal probe-gated endpoints


# ==================== Health & Info ====================


@app.get("/", tags=["info"])
async def root():
    """API information."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }


# Keys published by the public GET /config (BITB-307). Only what shipped clients read:
# web serverConfig.tsx (chat.max_message_length, chat.session_max_requests,
# features.tts_enabled), web turnstile.tsx (security.turnstile_*), Android
# ConfigResponseDto (chat.*, features.tts_enabled). Provider/model/telemetry detail lives
# behind the probe secret at GET /api/v1/admin/config.
PUBLIC_CONFIG_KEYS: dict[str, set[str]] = {
    "chat": {"max_message_length", "session_max_requests"},
    "features": {"tts_enabled"},
    "security": {"turnstile_enabled", "turnstile_site_key"},
}


def build_public_config() -> dict:
    """Public, non-sensitive configuration clients need."""
    return {
        "chat": {
            "max_message_length": settings.max_message_length,
            "session_max_requests": settings.rate_limit_session_max_requests,
        },
        "features": {
            "tts_enabled": settings.tts_enabled,
        },
        "security": {
            "turnstile_enabled": settings.turnstile_enabled,
            "turnstile_site_key": (
                settings.turnstile_site_key if settings.turnstile_enabled else None
            ),
        },
    }


def build_admin_config() -> dict:
    """Diagnostic configuration detail (provider/model/telemetry) for operators."""
    # Get the actual model being used based on provider
    llm_model = effective_llm_model(settings)

    return {
        **build_public_config(),
        "telemetry": {
            "appinsights_configured": bool(_appinsights_conn),
            "appinsights_initialized": _appinsights_initialized,
        },
        "llm": {
            "provider": settings.llm_provider,
            "model": llm_model,
            "temperature": settings.llm_temperature,
            "max_tokens": settings.llm_max_tokens,
        },
        "embedding": {
            "provider": settings.embedding_provider,
            "model": settings.embedding_model,
            "dimensions": settings.embedding_dimensions,
        },
    }


@app.get("/config", tags=["info"])
async def get_config():
    """Get public client configuration (limits, feature flags, Turnstile site key)."""
    return build_public_config()


# Client-error report types the frontend may send. Keeping this a bounded set
# controls the cardinality of the client.errors_total metric's `type` label;
# anything else collapses to "other".
_CLIENT_ERROR_TYPES = {
    "window_onerror",
    "unhandledrejection",
    "api_failure",
    "react_render",
}


# BITB-346: rejections happen before the handler runs, so they are counted separately. The
# mapping is the only source of the `route` label, which keeps its cardinality bounded.
_TELEMETRY_ROUTES = {
    "/api/v1/client-errors": "client_errors",
    "/api/v1/client-events": "client_events",
}


def _record_telemetry_rejection(path: str, reason: Literal["invalid_body", "rate_limited"]) -> None:
    """Count a rejected telemetry report; other paths are ignored."""
    route = _TELEMETRY_ROUTES.get(path)
    if route is not None:
        client_telemetry_rejected_counter.add(1, {"route": route, "reason": reason})


# BITB-310: telemetry endpoints use an IP-only limiter (shared bucket for both routes) so a stray
# `session_id` in the body can never be charged against a chat session's lifetime cap.
_telemetry_rate_limit = require_ip_rate_limit(
    "telemetry",
    lambda: settings.rate_limit_telemetry_per_minute,
    on_rejected=lambda request: _record_telemetry_rejection(request.url.path, "rate_limited"),
)


class ClientErrorReport(BaseModel):
    """Body for POST /api/v1/client-errors. `detail` is truncated server-side.

    extra="forbid" (BITB-310): the only shipped senders (frontend clientErrorReporter.ts and
    turnstile.tsx) post exactly `{type, detail}` and Android does not call this endpoint
    (verified 2026-11-19), so unknown fields such as `session_id` are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    type: str = Field(default="unknown", max_length=64)
    detail: str = Field(default="", max_length=4096)


def _normalize_client_error_type(raw: str) -> str:
    """Collapse the reported type to a bounded metric label (Turnstile reports
    prefix their type with `turnstile_`)."""
    if raw in _CLIENT_ERROR_TYPES:
        return raw
    if raw.startswith("turnstile"):
        return "turnstile"
    return "other"


@app.post(
    "/api/v1/client-errors",
    include_in_schema=False,
    dependencies=[Depends(_telemetry_rate_limit)],
)
async def report_client_error(report: ClientErrorReport, request: Request):
    """Receive client-side error reports (JS/render/API failures, Turnstile).

    Records the client.errors_total metric so a spike (e.g. a browser-only
    outage) alerts, and logs a bounded warning. Gated by
    client_error_reporting_enabled; rate-limited via the shared dependency.
    """
    if not settings.client_error_reporting_enabled:
        return {"status": "disabled"}

    metric_type = _normalize_client_error_type(report.type)
    client_errors_counter.add(1, {"type": metric_type})

    detail = report.detail[: settings.client_error_max_detail_chars]
    client_ip = resolve_client_ip(request)
    logger.warning(
        "Client error report: %s — %s",
        report.type,
        detail,
        extra={
            "error_type": report.type,
            "error_metric_type": metric_type,
            "error_detail": detail,
            "user_agent": request.headers.get("user-agent"),
            "ip": client_ip,
        },
    )
    return {"status": "ok"}


# BITB-119 / BITB-247: read-aloud client events. Event, locale and three coarse enums
# (platform, browser family, OS family) only — never message text, IDs, IP or user
# agent. Everything is whitelisted/normalized so cardinality is bounded.
_CLIENT_EVENT_LOCALES = frozenset(
    {"en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"}
)
_CLIENT_EVENT_PLATFORMS = frozenset({"web", "android"})
_CLIENT_EVENT_BROWSERS = frozenset(
    {"chrome", "firefox", "safari", "edge", "samsung", "app", "other"}
)
_CLIENT_EVENT_OSES = frozenset({"android", "ios", "linux", "windows", "macos", "other"})


class ClientEvent(BaseModel):
    """Body for POST /api/v1/client-events. Unknown events/extra fields -> 422.

    ``platform``/``browser``/``os`` are free strings on the wire (so a newer client
    with a new family never gets a 422) and normalized server-side.
    """

    model_config = ConfigDict(extra="forbid")

    event: Literal[
        "tts_started", "tts_completed", "tts_start_failed", "tts_error", "tts_unavailable"
    ]
    locale: str = Field(default="", max_length=16)
    platform: str = Field(default="web", max_length=16)
    browser: str = Field(default="other", max_length=16)
    os: str = Field(default="other", max_length=16)


def _normalize_client_event_locale(raw: str) -> str:
    """Reduce a BCP-47-ish tag (``zh-CN``, ``pt_BR``) to a supported locale, else ``other``."""
    primary = raw.strip().lower().replace("_", "-").split("-")[0]
    return primary if primary in _CLIENT_EVENT_LOCALES else "other"


def _normalize_client_event_enum(raw: str, allowed: frozenset[str], default: str) -> str:
    value = raw.strip().lower()
    return value if value in allowed else default


@app.post(
    "/api/v1/client-events",
    include_in_schema=False,
    dependencies=[Depends(_telemetry_rate_limit)],
)
async def report_client_event(event: ClientEvent):
    """Count a whitelisted client telemetry event (no logging of IP / user agent)."""
    attrs = {
        "event": event.event,
        "locale": _normalize_client_event_locale(event.locale),
        "platform": _normalize_client_event_enum(event.platform, _CLIENT_EVENT_PLATFORMS, "web"),
        "browser": _normalize_client_event_enum(event.browser, _CLIENT_EVENT_BROWSERS, "other"),
        "os": _normalize_client_event_enum(event.os, _CLIENT_EVENT_OSES, "other"),
    }
    client_tts_events_counter.add(1, attrs)
    # Daily aggregate for the weekly report. record_tts_event never raises.
    await record_tts_event(**attrs)
    return {"status": "ok"}


@app.get("/debug/embeddings", tags=["debug"], dependencies=[Depends(require_local_access)])
async def debug_embeddings():
    """
    Debug endpoint to check embedding dimensions.

    **Access restricted to local/internal networks only.**

    Compares configured dimensions vs actual database dimensions.
    Useful for diagnosing dimension mismatch errors.
    """
    from sqlalchemy import text

    from providers import get_embedding_provider
    from scripture.database import async_session_factory

    result = {
        "config": {
            "embedding_provider": settings.embedding_provider,
            "embedding_model": settings.embedding_model,
            "configured_dimensions": settings.embedding_dimensions,
        },
        "provider": {},
        "database": {},
        "match": False,
    }

    # Check provider dimensions
    try:
        provider = get_embedding_provider()
        test_embedding = await provider.embed("test")
        result["provider"] = {
            "name": provider.provider_name,
            "actual_dimensions": len(test_embedding.embedding),
            "healthy": True,
        }
    except Exception as e:
        result["provider"] = {"error": str(e), "healthy": False}

    # Check database embedding dimensions
    try:
        async with async_session_factory() as session:
            # Check if verses table has embeddings and their dimensions
            query = text("""
                SELECT
                    COUNT(*) as total_verses,
                    COUNT(embedding) as verses_with_embeddings,
                    CASE WHEN COUNT(embedding) > 0
                        THEN array_length(embedding::real[], 1)
                        ELSE NULL
                    END as embedding_dimensions
                FROM verses
                LIMIT 1
            """)
            db_result = await session.execute(query)
            row = db_result.fetchone()

            result["database"] = {
                "total_verses": row[0],
                "verses_with_embeddings": row[1],
                "embedding_dimensions": row[2],
                "connected": True,
            }
    except Exception as e:
        result["database"] = {"error": str(e), "connected": False}

    # Check if dimensions match
    provider_dims = result["provider"].get("actual_dimensions")
    db_dims = result["database"].get("embedding_dimensions")
    config_dims = settings.embedding_dimensions

    result["match"] = (
        provider_dims == db_dims == config_dims if all([provider_dims, db_dims]) else False
    )
    result["diagnosis"] = []

    if provider_dims and provider_dims != config_dims:
        result["diagnosis"].append(
            f"Provider returns {provider_dims} dims but config says {config_dims}"
        )
    if db_dims and db_dims != config_dims:
        result["diagnosis"].append(f"Database has {db_dims} dims but config says {config_dims}")
    if provider_dims and db_dims and provider_dims != db_dims:
        result["diagnosis"].append(
            f"MISMATCH: Provider={provider_dims} dims, Database={db_dims} dims. "
            "You need to regenerate embeddings with the current provider."
        )

    if not result["diagnosis"]:
        result["diagnosis"].append("All dimensions match correctly")

    return result


# ==================== Error Handlers ====================


def _printable(part: object) -> object:
    """Replace unencodable characters in a ``loc`` part (a client-chosen key)."""
    if isinstance(part, str):
        return part.encode("utf-8", "replace").decode("utf-8")
    return part


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> Response:
    """FastAPI's 422, made safe for input it cannot render (BITB-483).

    The default echoes the rejected ``input``; an unpaired surrogate or NaN there makes
    rendering raise, which would turn the 422 into a 500. Only then is the echo dropped.
    """
    try:
        return await request_validation_exception_handler(request, exc)
    except (ValueError, RecursionError):  # UnicodeEncodeError is a ValueError
        detail = [
            {
                "type": error["type"],
                "loc": [_printable(part) for part in error["loc"]],
                "msg": _printable(error["msg"]),
            }
            for error in exc.errors()
        ]
        # ASCII-only, so no character in `detail` can break the rendering again.
        return Response(
            json.dumps({"detail": detail}, ensure_ascii=True),
            status_code=422,
            media_type="application/json",
        )


@app.exception_handler(ProviderError)
async def provider_error_handler(request, exc: ProviderError):
    """Handle LLM provider errors.

    The full exception is logged; the client only gets a generic message (BITB-307) so
    upstream error text and deployment hints are never disclosed.
    """
    logger.error("LLM provider error: %s", exc, exc_info=exc)
    return JSONResponse(
        status_code=503,
        content={
            "error": "LLM Provider Error",
            "detail": "The AI service is temporarily unavailable.",
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Count rejected telemetry bodies (BITB-346); the response is FastAPI's stock 422."""
    _record_telemetry_rejection(request.url.path, "invalid_body")
    return await request_validation_exception_handler(request, exc)


if __name__ == "__main__":
    import uvicorn

    # nosec B104: Binding to 0.0.0.0 is intentional for Docker container accessibility
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=settings.debug)  # nosec
