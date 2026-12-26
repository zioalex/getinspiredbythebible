"""Total ceiling on paid calls from endpoints without a Turnstile check (BITB-482).

Per-IP limits bound one caller; this bounds all callers together, so the provider bill has an
upper limit however many addresses are in use. It counts in the shared rate-limit store, so the
ceiling holds across replicas.

A denied call is never an error for the caller: each endpoint answers without the paid step.
While the store keeps failing the paid step is skipped too, because an uncounted call is an
unbounded one. The check may take a database connection: await it without holding another.
"""

from collections.abc import Awaitable, Callable
from functools import partial

from fastapi import Request

from config import settings

from .logging_config import get_logger
from .metrics import open_paid_calls_skipped_counter
from .monitor_probe import is_monitor_probe
from .rate_limiter import UNAVAILABLE_REASON, get_scoped_rate_limiter

logger = get_logger(__name__)

_SCOPE = "open_paid"

PaidCallCheck = Callable[[], Awaitable[bool]]


async def _allow_open_paid_call(request: Request, endpoint: str) -> bool:
    if not settings.rate_limit_enabled or is_monitor_probe(request):
        return True
    limiter = get_scoped_rate_limiter(_SCOPE, settings.rate_limit_open_paid_per_minute)
    allowed, reason = await limiter.check_rate_limit(f"{_SCOPE}:total")
    if not allowed:
        cause = "store_unavailable" if reason == UNAVAILABLE_REASON else "ceiling"
        open_paid_calls_skipped_counter.add(1, {"endpoint": endpoint, "reason": cause})
        logger.warning("Paid call skipped", extra={"endpoint": endpoint, "reason": cause})
    return allowed


def open_paid_call_check(endpoint: str) -> Callable[[Request], PaidCallCheck]:
    """Build a FastAPI dependency that yields an ``await``-able check for ``endpoint``.

    The route awaits the check right before the paid step, so a request that turns out not to need
    one does not use up the ceiling. ``endpoint`` is a metric label: pass a constant.
    """

    def _dependency(request: Request) -> PaidCallCheck:
        return partial(_allow_open_paid_call, request, endpoint)

    return _dependency
