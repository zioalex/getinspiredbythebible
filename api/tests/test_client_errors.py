"""Tests for the client-error reporting endpoint (BITB-066)."""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

from main import _normalize_client_error_type, app  # noqa: E402

client = TestClient(app)


def test_client_errors_accepts_valid_report():
    resp = client.post(
        "/api/v1/client-errors",
        json={"type": "window_onerror", "detail": "boom"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_client_errors_defaults_missing_fields():
    # Empty body is valid — both fields default.
    resp = client.post("/api/v1/client-errors", json={})
    assert resp.status_code == 200


def test_client_errors_rejects_oversized_detail():
    # detail has a max_length of 4096 on the model → 422.
    resp = client.post(
        "/api/v1/client-errors",
        json={"type": "api_failure", "detail": "x" * 5000},
    )
    assert resp.status_code == 422


def test_normalize_client_error_type_bounds_cardinality():
    assert _normalize_client_error_type("window_onerror") == "window_onerror"
    assert _normalize_client_error_type("unhandledrejection") == "unhandledrejection"
    # Turnstile reports (prefixed) collapse to a single label.
    assert _normalize_client_error_type("turnstile_error") == "turnstile"
    # Anything unknown collapses to "other" to bound metric cardinality.
    assert _normalize_client_error_type("some_random_type") == "other"


def test_client_errors_rejects_extra_fields():
    # BITB-310: unknown fields (notably a stray session_id) are a 422, not silently accepted.
    resp = client.post(
        "/api/v1/client-errors",
        json={"type": "x", "detail": "y", "session_id": "s"},
    )
    assert resp.status_code == 422


# --- BITB-310: telemetry rate limiting is IP-only and never touches chat budgets -------------

import pytest  # noqa: E402

from config import settings  # noqa: E402
from utils.rate_limiter import (  # noqa: E402
    get_rate_limiter,
    get_scoped_rate_limiter,
    reset_rate_limiter,
)

TELEMETRY_LIMIT = 3
SESSION = "chat-session-abc"
ERROR_BODY = {"type": "window_onerror", "detail": "boom"}
EVENT_BODY = {"event": "tts_started", "locale": "en"}


@pytest.fixture
def limited(monkeypatch):
    """Memory-backed limiter, tiny telemetry cap, fresh state, IP picked by X-Test-IP."""
    reset_rate_limiter()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_backend", "memory")
    monkeypatch.setattr(settings, "rate_limit_telemetry_per_minute", TELEMETRY_LIMIT)
    monkeypatch.setattr(
        "utils.security.get_client_ip", lambda r: r.headers.get("x-test-ip", "10.0.0.1")
    )
    with patch("main.record_tts_event", new=AsyncMock(return_value=True)):
        yield TestClient(app)
    reset_rate_limiter()


def test_telemetry_with_session_id_does_not_charge_chat_session(limited):
    # Both routes, body carries a real chat session_id. client-errors now 422s (extra=forbid)
    # and client-events 422s (extra=forbid) — either way the chat budget must stay untouched.
    chat = get_rate_limiter()
    before = chat.check_rate_limit
    calls = []

    async def spy(*args, **kwargs):
        calls.append(args)
        return await before(*args, **kwargs)

    chat.check_rate_limit = spy  # type: ignore[method-assign]
    try:
        for _ in range(TELEMETRY_LIMIT):
            limited.post("/api/v1/client-errors", json={**ERROR_BODY, "session_id": SESSION})
            limited.post("/api/v1/client-events", json={**EVENT_BODY, "session_id": SESSION})
    finally:
        chat.check_rate_limit = before  # type: ignore[method-assign]
    assert calls == []

    # The session still has its full lifetime budget.
    import asyncio

    async def drain():
        results = []
        for _ in range(settings.rate_limit_session_max_requests):
            results.append((await get_rate_limiter().check_rate_limit("9.9.9.9", SESSION))[0])
        return results

    assert all(asyncio.run(drain()))


def test_telemetry_over_limit_is_429_and_chat_limiter_unused(limited):
    chat = get_rate_limiter()
    chat.check_rate_limit = AsyncMock(side_effect=AssertionError("chat limiter consulted"))  # type: ignore[method-assign]
    h = {"X-Test-IP": "1.1.1.1"}
    # The two routes share one bucket: 2 errors + 1 event use the whole budget.
    assert limited.post("/api/v1/client-errors", json=ERROR_BODY, headers=h).status_code == 200
    assert limited.post("/api/v1/client-errors", json=ERROR_BODY, headers=h).status_code == 200
    assert limited.post("/api/v1/client-events", json=EVENT_BODY, headers=h).status_code == 200
    for path, body in (
        ("/api/v1/client-errors", ERROR_BODY),
        ("/api/v1/client-events", EVENT_BODY),
    ):
        resp = limited.post(path, json=body, headers=h)
        assert resp.status_code == 429
        assert resp.json()["detail"] == {"error": "Rate limit exceeded", "retry_after": 60}
    # Another IP is unaffected.
    other = {"X-Test-IP": "2.2.2.2"}
    assert limited.post("/api/v1/client-errors", json=ERROR_BODY, headers=other).status_code == 200


@pytest.mark.asyncio
async def test_telemetry_bucket_is_scope_prefixed_and_leaves_chat_alone(limited):
    """The bucket key must carry the `telemetry:` scope prefix.

    Under the production `postgres` backend every scoped limiter shares the
    `rate_limit_hits` table, so that prefix is the *only* thing separating telemetry
    from the chat IP bucket — asserting the key is what makes dropping it
    (`utils/security.py`, `f"{scope}:{ip_address}"`) fail here. Comparing two
    *separately constructed* limiters would not: under the memory backend each one
    gets its own store, so isolation would hold by construction whatever the key.
    End-to-end isolation against a real shared table is BITB-345.
    """
    h = {"X-Test-IP": "3.3.3.3"}
    telemetry = get_scoped_rate_limiter("telemetry", TELEMETRY_LIMIT)
    inner = telemetry.check_rate_limit
    keys: list = []

    async def spy(key, *args, **kwargs):
        keys.append(key)
        return await inner(key, *args, **kwargs)

    telemetry.check_rate_limit = spy  # type: ignore[method-assign]
    try:
        for _ in range(TELEMETRY_LIMIT):
            assert (
                limited.post("/api/v1/client-errors", json=ERROR_BODY, headers=h).status_code == 200
            )
        assert limited.post("/api/v1/client-errors", json=ERROR_BODY, headers=h).status_code == 429
    finally:
        telemetry.check_rate_limit = inner  # type: ignore[method-assign]

    # Every charge went to the scope-prefixed key, never to the bare IP (the chat IP key).
    assert keys == ["telemetry:3.3.3.3"] * (TELEMETRY_LIMIT + 1)
    assert "3.3.3.3" not in keys

    # The chat limiter's own bucket for that IP is untouched.
    ok, _ = await get_rate_limiter().check_rate_limit("3.3.3.3", None)
    assert ok


# --- BITB-346: rejected telemetry is counted, with responses unchanged ------------------------

from fastapi import Depends, FastAPI  # noqa: E402
from fastapi.exception_handlers import request_validation_exception_handler  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402

from main import _record_telemetry_rejection  # noqa: E402
from utils.security import require_ip_rate_limit  # noqa: E402

TELEMETRY_CASES = [
    ("/api/v1/client-errors", "client_errors", ERROR_BODY),
    ("/api/v1/client-events", "client_events", EVENT_BODY),
]


@pytest.fixture
def rejected():
    with patch("main.client_telemetry_rejected_counter") as counter:
        yield counter


def _stock_422(path: str, **request_kwargs):
    """The same request against the app with FastAPI's default validation handler."""
    ours = app.exception_handlers[RequestValidationError]
    app.exception_handlers[RequestValidationError] = request_validation_exception_handler
    app.middleware_stack = None  # rebuilt on the next request
    try:
        return TestClient(app).post(path, **request_kwargs)
    finally:
        app.exception_handlers[RequestValidationError] = ours
        app.middleware_stack = None


@pytest.mark.parametrize("path,route,body", TELEMETRY_CASES)
@pytest.mark.parametrize("kind", ["unknown_field", "malformed_json"])
def test_invalid_body_is_counted_and_response_unchanged(limited, rejected, path, route, body, kind):
    if kind == "unknown_field":
        kwargs = {"json": {**body, "session_id": SESSION}}
    else:
        kwargs = {"content": b"{not json", "headers": {"content-type": "application/json"}}

    resp = limited.post(path, **kwargs)

    assert resp.status_code == 422
    rejected.add.assert_called_once_with(1, {"route": route, "reason": "invalid_body"})
    stock = _stock_422(path, **kwargs)
    assert (resp.status_code, resp.json()) == (stock.status_code, stock.json())


@pytest.mark.parametrize("path,route,body", TELEMETRY_CASES)
def test_rate_limited_is_counted_and_accepted_reports_are_not(limited, rejected, path, route, body):
    for _ in range(TELEMETRY_LIMIT):
        assert limited.post(path, json=body).status_code == 200
    rejected.add.assert_not_called()

    resp = limited.post(path, json=body)

    assert resp.status_code == 429
    assert resp.json() == {"detail": {"error": "Rate limit exceeded", "retry_after": 60}}
    rejected.add.assert_called_once_with(1, {"route": route, "reason": "rate_limited"})


def test_422_on_another_route_is_not_counted(limited, rejected):
    resp = limited.post("/api/v1/chat", json={})

    assert resp.status_code == 422
    rejected.add.assert_not_called()
    assert resp.json() == _stock_422("/api/v1/chat", json={}).json()


@pytest.mark.parametrize("path", ["/api/v1/chat", "/api/v1/client-errors/x", "client_errors", ""])
def test_unknown_path_cannot_reach_the_metric(rejected, path):
    _record_telemetry_rejection(path, "invalid_body")
    rejected.add.assert_not_called()


def test_scope_without_callback_still_gets_the_standard_429(limited, rejected):
    other = FastAPI()

    @other.get("/x", dependencies=[Depends(require_ip_rate_limit("bitb346", 1))])
    async def _x():
        return {}

    other_client = TestClient(other)
    assert other_client.get("/x").status_code == 200
    resp = other_client.get("/x")
    assert resp.status_code == 429
    assert resp.json() == {"detail": {"error": "Rate limit exceeded", "retry_after": 60}}
    rejected.add.assert_not_called()
