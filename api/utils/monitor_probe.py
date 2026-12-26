"""
Synthetic-monitor probe bypass.

Production has Turnstile and rate limits enabled. A server-to-server probe
(GitHub Actions runner) cannot produce a valid Turnstile token, so we let
authorized probes opt-in via a shared secret header. The probe sends:

    X-Monitor-Probe-Secret: <value>

If the value matches `settings.monitor_probe_secret` OR the separate,
rotatable `settings.smoke_probe_secret` (constant-time compare), Turnstile and
per-IP/session rate limits are skipped for the request. Other guardrails
(content filter, request validation, application logic) still apply, so the
probe exercises the same code path as a real user.

The two secrets serve different callers: `monitor_probe_secret` is for the
server-to-server GitHub Actions probes; `smoke_probe_secret` (BITB-064) is for
the browser smoke test, which injects it into the ephemeral CI browser only —
never into the shipped bundle. Keeping them distinct makes the browser-facing
one independently revocable.

Bypass is fail-closed: if both secrets are unset/empty, the header is ignored
regardless of value.

Probe requests are also marked for metrics (BITB-314): routes that run the content-safety
check depend on :func:`mark_synthetic_probe`, and the content-safety counters then carry
``synthetic="true"`` so the SLO queries can exclude monitor traffic.
"""

import hmac
from contextvars import ContextVar

from fastapi import Request

from config import settings

PROBE_HEADER = "X-Monitor-Probe-Secret"  # noqa: S105 - header name, not a secret

_synthetic_request: ContextVar[bool] = ContextVar("synthetic_request", default=False)


def is_monitor_probe(request: Request) -> bool:
    """Return True iff the request is an authorized synthetic monitor probe
    (server-to-server monitor secret) or the browser smoke test (smoke secret)."""
    provided = request.headers.get(PROBE_HEADER)
    if not provided:
        return False
    # compare_digest raises on non-ASCII str, so compare bytes. Starlette decodes
    # headers as latin-1; encoding the same way restores the bytes on the wire.
    try:
        provided_bytes = provided.encode("latin-1")
    except UnicodeEncodeError:
        return False
    # Compare against every configured secret; constant-time per candidate.
    # An unset or empty secret is skipped, so it can never match.
    for expected in (settings.monitor_probe_secret, settings.smoke_probe_secret):
        # surrogateescape restores the raw bytes of a non-UTF-8 environment variable.
        if expected and hmac.compare_digest(
            expected.encode("utf-8", "surrogateescape"), provided_bytes
        ):
            return True
    return False


async def mark_synthetic_probe(request: Request) -> None:
    """FastAPI dependency: record whether this request is a synthetic probe (BITB-314).

    Always sets the flag, ``False`` included, so nothing leaks between requests sharing a
    context. Must stay ``async``: a sync dependency runs in a threadpool and its ``set()``
    would be lost.
    """
    _synthetic_request.set(is_monitor_probe(request))


def is_synthetic_request() -> bool:
    """True while serving a request marked as a synthetic monitor probe."""
    return _synthetic_request.get()
