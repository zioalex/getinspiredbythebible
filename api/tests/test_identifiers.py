"""BITB-480: client-supplied identifiers are allowlisted before any other code sees them."""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from chat.service import ChatRequest, FinalizeRequest
from main import app
from utils.identifiers import clean_request_id, clean_session_id
from utils.security import require_rate_limit

NOT_STRINGS = [None, 0, 12345, 1.5, True, [], ["a"], {}, {"a": 1}, b"abc"]
BAD_TEXT = [
    "",
    " ",
    "a b",
    "a\x00b",
    "abc\n",
    "\nabc",
    "a*b",
    "a/b",
    "a;b",
    "a'b",
    "è",
    "１２３",
    "a" * 65,
]


@pytest.mark.parametrize("clean", [clean_session_id, clean_request_id])
class TestAllowlist:
    @pytest.mark.parametrize("value", NOT_STRINGS + BAD_TEXT)
    def test_malformed_is_none(self, clean, value):
        assert clean(value) is None

    @pytest.mark.parametrize("value", ["a", "a" * 64, "test-request_123", str(uuid.uuid4())])
    def test_well_formed_is_unchanged(self, clean, value):
        assert clean(value) == value


@pytest.mark.parametrize("value", [v for v in BAD_TEXT if v] + ["ok-1_A", "a" * 64])
def test_chat_models_and_the_limiter_agree(value):
    """One rule: what the chat request accepts is exactly what the limiter counts."""
    accepted = clean_session_id(value) is not None
    models = [
        lambda: ChatRequest(message="hi", session_id=value),
        lambda: FinalizeRequest(message="hi", assistant_text="x", reason="eof", session_id=value),
    ]
    for build in models:
        if accepted:
            assert build().session_id == value
        else:
            with pytest.raises(ValidationError):
                build()


class TestRequestIdHeader:
    client = TestClient(app)

    @pytest.mark.parametrize("sent", ["a b", "a*b", "a;b", "a/b", "a" * 65, ""])
    def test_malformed_header_is_replaced_by_a_uuid(self, sent):
        returned = self.client.get("/health/live", headers={"X-Request-ID": sent}).headers[
            "x-request-id"
        ]
        assert returned != sent
        assert str(uuid.UUID(returned)) == returned

    def test_well_formed_header_is_kept(self):
        response = self.client.get("/health/live", headers={"X-Request-ID": "trace_1.a-B"})
        assert response.headers["x-request-id"] == "trace_1.a-B"


class _Request:
    method = "POST"
    client = None

    def __init__(self, body):
        self.headers: dict[str, str] = {}
        self._body = body

    async def json(self):
        return self._body


class TestRateLimitDependency:
    async def _session_id_seen(self, body):
        limiter = AsyncMock()
        limiter.check_rate_limit = AsyncMock(return_value=(True, None))
        with (
            patch("utils.security.settings.rate_limit_enabled", True),
            patch("utils.security.get_rate_limiter", return_value=limiter),
        ):
            await require_rate_limit(_Request(body))  # type: ignore[arg-type]
        limiter.check_rate_limit.assert_awaited_once()  # the IP limit always applies
        return limiter.check_rate_limit.await_args.args[1]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("value", NOT_STRINGS + BAD_TEXT)
    async def test_malformed_session_id_counts_as_absent(self, value):
        assert await self._session_id_seen({"session_id": value}) is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("body", [[], "text", 1, None, {}])
    async def test_body_without_a_session_id(self, body):
        assert await self._session_id_seen(body) is None

    @pytest.mark.asyncio
    async def test_well_formed_session_id_is_passed_on(self):
        assert await self._session_id_seen({"session_id": "session-1"}) == "session-1"
