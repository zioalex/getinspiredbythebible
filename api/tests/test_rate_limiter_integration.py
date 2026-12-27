"""
Integration test for the Postgres-backed rate limiter (BITB-061), run against
a real database instead of mocking the session.

Why this file exists
---------------------
`test_rate_limiter.py`'s concurrency proof runs `asyncio.gather` over a single
in-process `InMemoryStore`, which was never the problem — a single process
serializes fine even without a lock (no `await` inside its critical section).
The actual bug this migration fixes only shows up **across separate
connections/replicas**: two independent sessions racing the same session's
lifetime counter must not double-count or lose an increment. That needs a
real Postgres and real concurrent connections, which mocks can't reproduce.

Applies migration 009's DDL (idempotent) against whatever `DATABASE_URL`
points at, then hammers the real `PostgresStore` with concurrent connections.
Cleans up only the rows it created, keyed by a unique test-run prefix, so it
never touches unrelated data in a shared test database.

Skips automatically when no Postgres is reachable (e.g. local runs without a
DB). CI's `backend-tests` job provides a service container with
`DATABASE_URL` set, so this runs on every PR.
"""

import ast
import asyncio
import secrets
from pathlib import Path
from unittest.mock import patch

import pytest
import pytest_asyncio
from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from config import settings
from scripture.database import get_async_database_url
from utils.client_ip import rate_limit_ip_key
from utils.rate_limiter import RateLimiter, get_rate_limiter, reset_rate_limiter
from utils.security import require_ip_rate_limit

_MIGRATION_009 = (
    Path(__file__).resolve().parents[2] / "scripts" / "migrations" / "009_add_rate_limit_tables.sql"
)


@pytest_asyncio.fixture
async def rate_limit_tables():
    """Ensures migration 009's tables exist against the real `DATABASE_URL`.
    Skips when Postgres is unreachable. Yields nothing usable by callers other
    than a live `scripture.database.async_session_factory` (imported fresh by
    `PostgresStore` inside `check_and_record`)."""
    # scripture.database's engine/pool is a module-level singleton that can
    # outlive the event loop it was created on -- pytest-asyncio gives each
    # test function its own loop, and asyncpg connections are bound to the
    # loop that opened them. Disposing here forces PostgresStore (which reuses
    # that same engine) to open fresh connections on *this* test's loop,
    # instead of occasionally handing back a stale connection from a prior
    # test's now-closed loop (observed as a spurious "Event loop is closed"
    # -> fallback -> one extra allowed request when run as part of the full
    # suite).
    from scripture import database as scripture_database

    await scripture_database.engine.dispose()

    url, connect_args = get_async_database_url()

    engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
    try:
        # Strip comment lines before splitting on ";" -- this migration's
        # prose comments contain semicolons of their own (e.g. "short-lived;
        # see migration 010"), which would otherwise split a statement in
        # the wrong place. asyncpg only executes one statement per call.
        sql_lines = (
            line
            for line in _MIGRATION_009.read_text().splitlines()
            if not line.strip().startswith("--")
        )
        async with engine.begin() as conn:
            for statement in "\n".join(sql_lines).split(";"):
                statement = statement.strip()
                if statement:
                    await conn.execute(text(statement))
    except Exception as exc:  # connection refused, auth failure, etc.
        await engine.dispose()
        pytest.skip(f"Postgres not reachable: {exc}")

    try:
        yield
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_lifetime_cap_holds_across_concurrent_connections(rate_limit_tables):
    """The whole point of BITB-061 phase 3: concurrent requests against the
    same session, from independent Postgres connections (not shared
    in-process state), must not double-count or lose an increment."""
    session_id = "itest-BITB-061-concurrent-session"
    ip = "203.0.113.1"  # TEST-NET-3, RFC 5737

    try:
        # Each RateLimiter/PostgresStore opens its own session via
        # scripture.database.async_session_factory, so N limiter instances
        # give N independent connections racing the same session_id.
        limiters = [
            RateLimiter(
                requests_per_minute=1000,
                session_requests_per_minute=1000,
                session_max_requests=10,
                backend="postgres",
            )
            for _ in range(50)
        ]

        results = await asyncio.gather(
            *[limiter.check_rate_limit(ip, session_id) for limiter in limiters]
        )

        allowed_count = sum(1 for allowed, _ in results if allowed)
        assert allowed_count == 10
    finally:
        # Clean up only what this test created.
        url, connect_args = get_async_database_url()
        engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM rate_limit_sessions WHERE session_id = :sid"),
                {"sid": session_id},
            )
            await conn.execute(
                text("DELETE FROM rate_limit_hits WHERE limit_key IN (:ip_key, :sess_key)"),
                {"ip_key": f"ip:{ip}", "sess_key": f"session:{session_id}"},
            )
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_value", ["a\x00b", 12345], ids=["server-side", "driver-side"])
async def test_rejected_values_do_not_open_the_breaker(rate_limit_tables, bad_value):
    """BITB-480: a value Postgres rejects is not an outage. Whatever one caller sends, the shared
    breaker stays closed and other callers are still checked against the real store. Bypasses the
    session-id allowlist in `require_rate_limit` on purpose: this is the second layer."""
    limiter = RateLimiter(requests_per_minute=1000, backend="postgres")
    victim_ip = "203.0.113.48"
    try:
        for _ in range(limiter._breaker.failure_threshold * 2):
            await limiter.check_rate_limit("203.0.113.47", bad_value)

        assert limiter._breaker.state == "closed"
        assert await limiter.check_rate_limit(victim_ip) == (True, None)
    finally:
        url, connect_args = get_async_database_url()
        engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM rate_limit_hits WHERE limit_key IN (:a, :b)"),
                {"a": "ip:203.0.113.47", "b": f"ip:{victim_ip}"},
            )
        await engine.dispose()


@pytest.mark.asyncio
async def test_other_store_errors_still_fail_closed():
    """Only rejected values are exempt: any other persistent store error opens the breaker."""
    limiter = RateLimiter(requests_per_minute=1000, backend="postgres")
    with patch.object(
        limiter._store,
        "check_and_record",
        side_effect=ProgrammingError("SELECT", {}, Exception("relation does not exist")),
    ):
        for _ in range(limiter._breaker.failure_threshold):
            result = await limiter.check_rate_limit("203.0.113.49")
    assert limiter._breaker.state == "open"
    assert result == (False, "Rate limiter temporarily unavailable")


# ---------------------------------------------------------------------------
# BITB-345: scoped limiters share `rate_limit_hits`; only the key prefix separates them
# ---------------------------------------------------------------------------

_API_DIR = Path(__file__).resolve().parents[1]
_SCOPE_LIMIT = 2


def _discover_ip_scopes() -> dict[str, str | None]:
    """Every ``require_ip_rate_limit`` scope in non-test api code, mapped to its pinned backend."""
    scopes: dict[str, str | None] = {}
    for path in sorted(_API_DIR.rglob("*.py")):
        parts = path.relative_to(_API_DIR).parts
        if parts[0] == "tests" or any(p.startswith(".") or p == "venv" for p in parts):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name != "require_ip_rate_limit":
                continue
            keywords = {kw.arg: kw.value for kw in node.keywords}
            scope = node.args[0] if node.args else keywords.get("scope")
            backend = keywords.get("backend", ast.Constant(None))
            where = f"{path.name}:{node.lineno}"
            assert isinstance(scope, ast.Constant) and isinstance(
                scope.value, str
            ), f"{where}: scope must be a string literal so this test can discover it"
            assert isinstance(backend, ast.Constant) and isinstance(
                backend.value, str | None
            ), f"{where}: backend must be a literal"
            scopes[scope.value] = backend.value
    return scopes


_IP_SCOPES = _discover_ip_scopes()
# A scope pinned to another backend (crisis: "memory") never touches the shared table.
_SHARED_SCOPES = sorted(s for s, backend in _IP_SCOPES.items() if backend in (None, "postgres"))


def test_ip_scope_discovery_finds_the_known_scopes():
    """Guards the parametrization below against silently collecting nothing."""
    shared = {"search", "feedback", "contact", "church", "chat_finalize", "telemetry"}
    assert shared <= set(_SHARED_SCOPES)
    assert _IP_SCOPES["crisis"] == "memory"


async def _allowed(scope: str, ip: str) -> bool:
    """One request from ``ip`` through the real dependency of ``scope``."""
    dependency = require_ip_rate_limit(scope, _SCOPE_LIMIT, backend=_IP_SCOPES[scope])
    request = Request(
        {"type": "http", "method": "POST", "path": "/", "headers": [], "client": (ip, 40000)}
    )
    try:
        await dependency(request)
    except HTTPException as exc:
        assert exc.status_code == 429
        return False
    return True


@pytest_asyncio.fixture
async def shared_bucket_ip(rate_limit_tables, monkeypatch):
    """A fresh IP with the production ``postgres`` backend switched on; removes its rows after."""
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_backend", "postgres")
    monkeypatch.setattr(settings, "rate_limit_requests_per_minute", _SCOPE_LIMIT)
    reset_rate_limiter()
    # RFC 2544 benchmarking range: not a trusted proxy, so it resolves as the client itself.
    ip = f"198.18.{secrets.randbelow(256)}.{secrets.randbelow(254) + 1}"
    try:
        yield ip
    finally:
        reset_rate_limiter()
        url, connect_args = get_async_database_url()
        engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
        async with engine.begin() as conn:
            for key in [f"ip:{ip}"] + [f"ip:{scope}:{ip}" for scope in _IP_SCOPES]:
                await conn.execute(
                    text("DELETE FROM rate_limit_hits WHERE limit_key = :key"), {"key": key}
                )
        await engine.dispose()


async def _hits_for(ip: str) -> dict[str, int]:
    """Rows per ``limit_key`` for ``ip`` in the shared table."""
    url, connect_args = get_async_database_url()
    engine = create_async_engine(url, poolclass=NullPool, connect_args=connect_args)
    async with engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT limit_key, count(*) FROM rate_limit_hits "
                "WHERE limit_key = :bare OR limit_key LIKE :scoped GROUP BY limit_key"
            ),
            {"bare": f"ip:{ip}", "scoped": f"ip:%:{ip}"},
        )
        hits = {key: count for key, count in result}
    await engine.dispose()
    return hits


@pytest.mark.asyncio
@pytest.mark.parametrize("exhausted", _SHARED_SCOPES)
async def test_exhausting_a_scope_leaves_other_scopes_and_chat_alone(shared_bucket_ip, exhausted):
    ip = shared_bucket_ip
    for _ in range(_SCOPE_LIMIT):
        assert await _allowed(exhausted, ip)
    assert not await _allowed(exhausted, ip)

    for other in sorted(set(_IP_SCOPES) - {exhausted}):
        assert await _allowed(other, ip), f"{exhausted} drained the {other} bucket"
    chat = await get_rate_limiter().check_rate_limit(rate_limit_ip_key(ip))
    assert chat == (True, None), f"{exhausted} drained the chat IP bucket"

    # Proves the shared store was really used (the in-memory fallback would also isolate),
    # and that memory-pinned scopes wrote nothing.
    expected = {f"ip:{scope}:{ip}": 1 for scope in _SHARED_SCOPES}
    expected[f"ip:{exhausted}:{ip}"] = _SCOPE_LIMIT
    expected[f"ip:{ip}"] = 1
    assert await _hits_for(ip) == expected


@pytest.mark.asyncio
async def test_scoped_limit_key_shape(shared_bucket_ip):
    """A scoped hit is stored as ``ip:<scope>:<ip>``; a key refactor must not merge buckets."""
    assert await _allowed("search", shared_bucket_ip)
    assert await _hits_for(shared_bucket_ip) == {f"ip:search:{shared_bucket_ip}": 1}
