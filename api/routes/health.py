"""
Health check routes for monitoring and orchestration.

Provides:
- /health - Comprehensive health check with component status
- /health/live - Liveness probe (is the process running?)
- /health/ready - Readiness probe (can we serve requests?)
- /health/content-safety-probe - Monitor-secret-only ML safety path probe (BITB-291)
"""

import asyncio
import resource
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from config import settings
from providers import ProviderError, get_embedding_provider, get_llm_provider
from scripture.database import async_session_factory
from utils.content_safety import get_content_safety_service
from utils.local_only import require_local_access
from utils.logging_config import get_logger
from utils.monitor_probe import is_monitor_probe, mark_synthetic_probe

logger = get_logger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


class ComponentHealth(BaseModel):
    """Health status of a single component."""

    status: str  # "healthy", "unhealthy", "degraded"
    latency_ms: float | None = None
    error: str | None = None
    details: dict[str, Any] | None = None


class HealthResponse(BaseModel):
    """Complete health check response."""

    status: str  # "healthy", "unhealthy", "degraded"
    version: str
    components: dict[str, ComponentHealth]
    memory: dict[str, Any]


# Fixed, non-identifying errors for the PUBLIC readiness probe (BITB-317). The raw driver
# exception can carry the DB host, port, user or SQL fragments; it is logged, never returned.
_PUBLIC_DB_TIMEOUT_ERROR = "database check timed out"
_PUBLIC_DB_UNAVAILABLE_ERROR = "database unavailable"


async def check_database_health(
    timeout: float | None = None, *, redact_errors: bool = False
) -> ComponentHealth:
    """Check database connectivity and measure latency.

    ``redact_errors=True`` (public ``/health/ready``) replaces the returned error with a
    fixed string; the full exception is still logged. ``/health`` is local-access-only
    and keeps the detail.

    ``timeout`` defaults to ``settings.health_check_timeout`` (the comprehensive
    ``/health`` budget). The readiness probe passes a shorter value so it answers
    within the platform probe deadline instead of hanging up to the full budget.
    """
    timeout = settings.health_check_timeout if timeout is None else timeout
    start = time.perf_counter()
    try:
        async with async_session_factory() as session:
            result = await asyncio.wait_for(
                session.execute(text("SELECT 1")),
                timeout=timeout,
            )
            result.scalar()
            latency_ms = (time.perf_counter() - start) * 1000
            return ComponentHealth(
                status="healthy",
                latency_ms=round(latency_ms, 2),
            )
    except TimeoutError:
        latency_ms = (time.perf_counter() - start) * 1000
        # Log so a stalled DB is visible to the log-scan even though the platform
        # readiness probe gives up (and stays silent) before this returns.
        logger.warning(
            f"Database health check timed out after {timeout}s (elapsed {latency_ms:.0f}ms)"
        )
        return ComponentHealth(
            status="unhealthy",
            error=(
                _PUBLIC_DB_TIMEOUT_ERROR
                if redact_errors
                else f"Database check timed out after {timeout}s"
            ),
        )
    except Exception as e:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.warning(f"Database health check failed: {e}")
        return ComponentHealth(
            status="unhealthy",
            latency_ms=round(latency_ms, 2),
            error=_PUBLIC_DB_UNAVAILABLE_ERROR if redact_errors else str(e),
        )


async def check_llm_health() -> ComponentHealth:
    """Check LLM provider connectivity."""
    start = time.perf_counter()
    try:
        provider = get_llm_provider()
        healthy = await asyncio.wait_for(
            provider.health_check(),
            timeout=settings.health_check_timeout,
        )
        latency_ms = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            status="healthy" if healthy else "unhealthy",
            latency_ms=round(latency_ms, 2),
            details={"provider": provider.provider_name},
        )
    except TimeoutError:
        logger.warning(
            f"LLM health check timed out after {settings.health_check_timeout}s "
            f"(provider={settings.llm_provider})"
        )
        return ComponentHealth(
            status="unhealthy",
            error=f"LLM check timed out after {settings.health_check_timeout}s",
            details={"provider": settings.llm_provider},
        )
    except ProviderError as e:
        latency_ms = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            status="unhealthy",
            latency_ms=round(latency_ms, 2),
            error=str(e),
            details={"provider": settings.llm_provider},
        )
    except Exception as e:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.warning(f"LLM health check failed: {e}")
        return ComponentHealth(
            status="unhealthy",
            latency_ms=round(latency_ms, 2),
            error=str(e),
            details={"provider": settings.llm_provider},
        )


async def check_embedding_health() -> ComponentHealth:
    """Check embedding provider connectivity with a test embedding."""
    start = time.perf_counter()
    try:
        provider = get_embedding_provider()
        # Generate a small test embedding
        result = await asyncio.wait_for(
            provider.embed("health check"),
            timeout=settings.health_check_timeout,
        )
        latency_ms = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            status="healthy",
            latency_ms=round(latency_ms, 2),
            details={
                "provider": provider.provider_name,
                "dimensions": len(result.embedding),
            },
        )
    except TimeoutError:
        logger.warning(
            f"Embedding health check timed out after {settings.health_check_timeout}s "
            f"(provider={settings.embedding_provider})"
        )
        return ComponentHealth(
            status="unhealthy",
            error=f"Embedding check timed out after {settings.health_check_timeout}s",
            details={"provider": settings.embedding_provider},
        )
    except ProviderError as e:
        latency_ms = (time.perf_counter() - start) * 1000
        return ComponentHealth(
            status="unhealthy",
            latency_ms=round(latency_ms, 2),
            error=str(e),
            details={"provider": settings.embedding_provider},
        )
    except Exception as e:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.warning(f"Embedding health check failed: {e}")
        return ComponentHealth(
            status="unhealthy",
            latency_ms=round(latency_ms, 2),
            error=str(e),
            details={"provider": settings.embedding_provider},
        )


def get_memory_info() -> dict[str, Any]:
    """Get current memory usage information."""
    try:
        # Get memory usage from resource module (works on Unix)
        usage = resource.getrusage(resource.RUSAGE_SELF)
        # maxrss is in kilobytes on Linux, bytes on macOS
        used_mb = usage.ru_maxrss / 1024  # Convert to MB (Linux)

        return {
            "used_mb": round(used_mb, 2),
            "limit_mb": settings.memory_warning_threshold_mb,
            "percent": round((used_mb / settings.memory_warning_threshold_mb) * 100, 1),
            "warning": used_mb > settings.memory_warning_threshold_mb,
        }
    except Exception as e:
        logger.warning(f"Could not get memory info: {e}")
        return {"error": str(e)}


@router.get("", response_model=HealthResponse, dependencies=[Depends(require_local_access)])
async def health_check():
    """
    Comprehensive health check with component-level status.

    **Access restricted to local/internal networks only.**

    Checks:
    - Database connectivity and latency
    - LLM provider availability
    - Embedding provider availability
    - Memory usage

    Returns:
    - status: "healthy" if all components healthy
    - status: "degraded" if some components unhealthy but app can still serve requests
    - status: "unhealthy" if critical components are down
    """
    # Run all health checks concurrently
    db_health, llm_health, embedding_health = await asyncio.gather(
        check_database_health(),
        check_llm_health(),
        check_embedding_health(),
    )

    components = {
        "database": db_health,
        "llm": llm_health,
        "embedding": embedding_health,
    }

    memory = get_memory_info()

    # Determine overall status
    # Database is critical - if it's down, we're unhealthy
    # LLM/Embedding degraded means we can still serve some requests
    if db_health.status == "unhealthy":
        overall_status = "unhealthy"
    elif llm_health.status == "unhealthy" or embedding_health.status == "unhealthy":
        overall_status = "degraded"
    else:
        overall_status = "healthy"

    response = HealthResponse(
        status=overall_status,
        version=settings.app_version,
        components=components,
        memory=memory,
    )

    # Return 503 if unhealthy for load balancer integration
    if overall_status == "unhealthy":
        return JSONResponse(status_code=503, content=response.model_dump())

    return response


@router.get("/live")
async def liveness_probe():
    """
    Liveness probe for Kubernetes/orchestration.

    Returns 200 if the process is running and can handle requests.
    This is a fast check that always succeeds if the app has started.

    Use this for restart decisions - if this fails, restart the container.
    """
    return {"status": "alive"}


@router.get("/ready")
async def readiness_probe():
    """
    Readiness probe for Kubernetes/orchestration.

    Returns 200 if the app can serve requests, 503 only when the database —
    the dependency that actually gates request serving — is unavailable.

    Intentionally cheap: it checks ONLY the database, with a short timeout
    (`settings.readiness_check_timeout`) that stays under the platform probe
    deadline (`deployment/main.tf` readiness_probe.timeout). The LLM and
    embedding providers are deliberately NOT probed here. Calling those external
    APIs on every scrape (~every 10s) made readiness exceed the probe deadline
    whenever a free-tier upstream was slow, flapping the pod for weeks while it
    was otherwise serving fine. Their health is covered by the comprehensive
    `/health` endpoint and by the LLM/embedding fallback metric alerts;
    single-dependency inference degradation still serves (degraded) responses
    and must not bounce the pod.
    """
    db_health = await check_database_health(
        timeout=settings.readiness_check_timeout, redact_errors=True
    )

    dependencies = {"database": db_health.status}

    if db_health.status == "unhealthy":
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "reason": "database_unavailable",
                "dependencies": dependencies,
                "error": db_health.error,
            },
        )

    return {
        "status": "ready",
        "database_latency_ms": db_health.latency_ms,
        "dependencies": dependencies,
    }


# Stages that count as the ML safety path (BITB-291).
_ML_DECIDERS = frozenset({"llama_guard", "openai_moderation", "azure"})


class ContentSafetyProbeRequest(BaseModel):
    """Body for the monitor-only content-safety probe."""

    message: str = Field(min_length=1, max_length=500)
    language: str = Field(default="en", max_length=8)


def require_monitor_probe(request: Request) -> None:
    """404 (indistinguishable from an unknown route) unless the probe secret matches.

    A dependency so it runs before request-body validation: an unauthorized caller sending a
    malformed body still gets 404, not a 422 that would reveal the endpoint exists.
    """
    if not is_monitor_probe(request):
        raise HTTPException(status_code=404, detail="Not Found")


@router.post(
    "/content-safety-probe",
    include_in_schema=False,
    dependencies=[Depends(require_monitor_probe), Depends(mark_synthetic_probe)],
)
async def content_safety_probe(body: ContentSafetyProbeRequest):
    """Run ONE content-safety check and report which stage decided (BITB-291).

    Authorized only by the monitor/smoke probe secret; any other caller gets a 404
    identical to an unknown route, because which classifier decided (e.g. keyword
    fallback active) is operationally sensitive. Calls the service directly: no chat,
    no LLM answer, and the synthetic message is never stored (no ``record_blocked_sample``).
    """
    start = time.perf_counter()
    result = await get_content_safety_service().check(body.message, body.language)
    return {
        "allowed": result.allowed,
        "decided_by": result.decided_by,
        "failover": result.failover,
        "ml_path": result.decided_by in _ML_DECIDERS,
        "reason": result.reason,
        "duration_ms": round((time.perf_counter() - start) * 1000, 1),
    }
