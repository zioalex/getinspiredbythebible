"""BITB-482: per-IP limits hold for IPv6, and paid calls without Turnstile have a total ceiling."""

import uuid
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from chat.service import ChatService, FinalizeRequest
from config import Settings, settings
from main import app
from providers import get_embedding_provider, get_llm_provider
from scripture import get_db_session
from scripture.search import SearchResults, VerseResult
from utils.client_ip import rate_limit_ip_key
from utils.open_paid_calls import open_paid_call_check
from utils.rate_limiter import reset_rate_limiter
from utils.security import require_ip_rate_limit, require_rate_limit

# (UI language, a translation in it)
TRANSLATIONS = {
    "en": "kjv",
    "it": "ita1927",
    "de": "schlachter",
    "es": "valera",
    "fr": "ls1910",
    "pt": "almeida",
    "ar": "arabicsv",
    "ru": "synodal",
    "zh": "cuv",
    "hi": "hindi",
    "ko": "krv",
}
QUERIES = {
    "en": "hope",
    "it": "speranza",
    "de": "Hoffnung",
    "es": "esperanza",
    "fr": "espérance",
    "pt": "esperança",
    "ar": "رجاء",
    "ru": "надежда",
    "zh": "盼望",
    "hi": "आशा",
    "ko": "소망",
}
PROBE = "probe-secret"  # pragma: allowlist secret
INGRESS = "10.0.0.7"


@pytest.fixture(autouse=True)
def limits():
    """Memory-backed limits with fresh counters."""
    reset_rate_limiter()
    with ExitStack() as stack:
        for name, value in {
            "rate_limit_enabled": True,
            "rate_limit_backend": "memory",
            "turnstile_enabled": False,
            "monitor_probe_secret": PROBE,
        }.items():
            stack.enter_context(patch.object(settings, name, value))
        yield stack
    reset_rate_limiter()


class TestRateLimitIpKey:
    @pytest.mark.parametrize(
        "ip,key",
        [
            ("2001:db8:1:2::1", "2001:db8:1:2::/64"),
            ("2001:db8:1:2:ffff:ffff:ffff:ffff", "2001:db8:1:2::/64"),
            ("2001:0DB8:0001:0002:0:0:0:5", "2001:db8:1:2::/64"),
            ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
            ("203.0.113.9", "203.0.113.9"),
            ("::ffff:203.0.113.9", "203.0.113.9"),
            ("unknown", "unknown"),
            ("not-an-ip", "not-an-ip"),
        ],
    )
    def test_table(self, ip, key):
        assert rate_limit_ip_key(ip) == key


class TestIpv6Limits:
    """Through the real client-IP resolution, for the chat limiter and the per-scope limiters."""

    @pytest.fixture(params=["chat", "scope"])
    def client(self, request, limits):
        limits.enter_context(patch.object(settings, "rate_limit_requests_per_minute", 2))
        dependency = (
            require_rate_limit if request.param == "chat" else require_ip_rate_limit("any-scope", 2)
        )
        limited = FastAPI()

        @limited.get("/x", dependencies=[Depends(dependency)])
        async def x():
            return {}

        return TestClient(limited, client=(INGRESS, 5555))

    def _codes(self, client, addresses):
        return [client.get("/x", headers={"X-Forwarded-For": a}).status_code for a in addresses]

    def test_one_network_shares_a_limit(self, client):
        assert self._codes(client, [f"2001:db8:1:2::{i}" for i in range(1, 5)]) == [
            200,
            200,
            429,
            429,
        ]

    def test_two_networks_do_not_share_a_limit(self, client):
        self._codes(client, ["2001:db8:1:2::1"] * 3)
        assert self._codes(client, ["2001:db8:1:3::1"]) == [200]

    @pytest.mark.parametrize("prefix", ["", "::ffff:"])
    def test_ipv4_stays_per_address(self, client, prefix):
        assert self._codes(client, [f"{prefix}203.0.113.{i}" for i in range(1, 6)]) == [200] * 5
        assert self._codes(client, [f"{prefix}203.0.113.1"] * 2) == [200, 429]


def test_violation_log_keeps_the_full_address(limits):
    limited = FastAPI()

    @limited.get("/x", dependencies=[Depends(require_ip_rate_limit("log-scope", 0))])
    async def x():
        return {}

    with patch("utils.security.log_security_violation") as log:
        TestClient(limited, client=(INGRESS, 1)).get(
            "/x", headers={"X-Forwarded-For": "2001:db8:1:2::77"}
        )
    assert log.call_args.kwargs["ip_address"] == "2001:db8:1:2::77"


@pytest.fixture
def search_client(limits):
    """The real app with a stub search service; every request comes from a new network."""
    service = MagicMock()
    service.search = AsyncMock(return_value=SearchResults(query="semantic", verses=[], passages=[]))

    async def text_search(query, limit, translation=None):
        verse = VerseResult(
            reference="John 3:16",
            text=f"[{translation}] {query}",
            book="John",
            chapter=3,
            verse=16,
            translation=translation,
        )
        return [verse][:limit]

    service.text_search = AsyncMock(side_effect=text_search)
    limits.enter_context(patch("routes.scripture.ScriptureSearchService", return_value=service))
    app.dependency_overrides[get_db_session] = lambda: AsyncMock()
    app.dependency_overrides[get_embedding_provider] = lambda: MagicMock()
    app.dependency_overrides[get_llm_provider] = lambda: MagicMock()
    client = TestClient(app, client=(INGRESS, 5555))
    counter = iter(range(1, 1000))

    def search(headers=None, **params):
        ip = f"2001:db8:{next(counter):x}::1"
        return client.get(
            "/api/v1/scripture/search",
            params={"q": "hope", **params},
            headers={"X-Forwarded-For": ip, **(headers or {})},
        )

    yield SimpleNamespace(search=search, service=service)
    app.dependency_overrides.clear()


class TestSearchCeiling:
    def test_all_callers_share_the_ceiling(self, search_client):
        with patch.object(settings, "rate_limit_open_paid_per_minute", 3):
            codes = [search_client.search().status_code for _ in range(5)]
        assert codes == [200] * 5
        assert search_client.service.search.await_count == 3
        assert search_client.service.text_search.await_count == 2

    @pytest.mark.parametrize("language", sorted(TRANSLATIONS))
    def test_fallback_answers_in_the_requested_translation(self, search_client, language):
        code, query = TRANSLATIONS[language], QUERIES[language]
        with patch.object(settings, "rate_limit_open_paid_per_minute", 0):
            response = search_client.search(q=query, translation=code, max_verses=4)
        assert response.status_code == 200
        body = response.json()
        search_client.service.search.assert_not_awaited()
        search_client.service.text_search.assert_awaited_once_with(query, 4, code)
        assert [(v["translation"], v["text"]) for v in body["verses"]] == [
            (code, f"[{code}] {query}")
        ]
        assert (body["query"], body["passages"]) == (query, [])

    def test_monitor_probe_is_exempt(self, search_client):
        with patch.object(settings, "rate_limit_open_paid_per_minute", 0):
            search_client.search(headers={"X-Monitor-Probe-Secret": PROBE})
        search_client.service.search.assert_awaited_once()

    def test_disabled_limits_disable_the_ceiling(self, search_client):
        with (
            patch.object(settings, "rate_limit_enabled", False),
            patch.object(settings, "rate_limit_open_paid_per_minute", 0),
        ):
            search_client.search()
        search_client.service.search.assert_awaited_once()

    def test_ceiling_is_counted_per_endpoint(self, search_client):
        with (
            patch.object(settings, "rate_limit_open_paid_per_minute", 0),
            patch("utils.open_paid_calls.open_paid_calls_skipped_counter") as counter,
        ):
            search_client.search()
        counter.add.assert_called_once_with(1, {"endpoint": "search", "reason": "ceiling"})


@pytest.mark.asyncio
async def test_store_outage_skips_the_paid_call_and_is_counted_apart():
    """An uncounted call is an unbounded one. The reason keeps an outage from paging as abuse."""
    request = MagicMock(headers={})
    may_call = open_paid_call_check("search")(request)

    def no_database():
        raise ConnectionError("down")

    with (
        patch.object(settings, "rate_limit_backend", "postgres"),
        patch("scripture.database.async_session_factory", no_database),
        patch("utils.open_paid_calls.open_paid_calls_skipped_counter") as counter,
    ):
        results = [await may_call() for _ in range(6)]
    assert results[-1] is False
    counter.add.assert_called_with(1, {"endpoint": "search", "reason": "store_unavailable"})


class TestFinalizeCeiling:
    REQUEST = {"message": "Tell me about love", "assistant_text": "Love is patient."}

    def _service(self):
        service = ChatService(AsyncMock(), AsyncMock(), AsyncMock())
        service._llm_follow_ups = AsyncMock(return_value=(["A chip?"], False))
        return service

    @pytest.mark.asyncio
    @pytest.mark.parametrize("language", sorted(TRANSLATIONS))
    @pytest.mark.parametrize("allowed", [True, False])
    async def test_ceiling_only_drops_the_generated_chips(self, language, allowed):
        service = self._service()
        request = FinalizeRequest(**self.REQUEST, reason="eof", language=language)
        with patch.object(settings, "chat_follow_ups_enabled", True):
            result = await service.finalize(request, may_call_llm=AsyncMock(return_value=allowed))
        assert service._llm_follow_ups.await_count == int(allowed)
        assert ("follow_ups" in result) is allowed
        assert result["truncated"] is False

    @pytest.mark.asyncio
    async def test_no_budget_is_used_when_no_llm_call_is_needed(self):
        may_call = AsyncMock(return_value=True)
        text = "Love is patient. <!-- FOLLOWUPS: What does this mean for me?|How can I pray? -->"
        request = FinalizeRequest(message="hi", assistant_text=text, reason="eof", language="en")
        with patch.object(settings, "chat_follow_ups_enabled", True):
            result = await self._service().finalize(request, may_call_llm=may_call)
        assert result["follow_ups"]
        may_call.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_failed_check_costs_the_chips_not_the_answer(self):
        request = FinalizeRequest(**self.REQUEST, reason="eof", language="en")
        with patch.object(settings, "chat_follow_ups_enabled", True):
            result = await self._service().finalize(
                request, may_call_llm=AsyncMock(side_effect=RuntimeError("boom"))
            )
        assert "follow_ups" not in result
        assert result["truncated"] is False

    def test_route_shares_the_ceiling_with_search(self, search_client):
        client = TestClient(app, client=(INGRESS, 5555))
        with (
            patch.object(settings, "rate_limit_open_paid_per_minute", 1),
            patch.object(settings, "chat_follow_ups_enabled", True),
            patch.object(ChatService, "_llm_follow_ups", AsyncMock(return_value=(["Q?"], False))),
        ):
            search_client.search()  # uses the only paid call
            response = client.post(
                "/api/v1/chat/finalize",
                json={**self.REQUEST, "reason": "eof", "session_id": str(uuid.uuid4())},
                headers={"X-Forwarded-For": "2001:db8:ffff::1"},
            )
        assert response.status_code == 200
        assert "follow_ups" not in response.json()


def test_negative_ceiling_is_rejected():
    with pytest.raises(ValueError):
        Settings(rate_limit_open_paid_per_minute=-1)
