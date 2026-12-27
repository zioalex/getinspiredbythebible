"""BITB-483: invalid text in a request body is a 422, never a 500."""

import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from config import settings
from main import app
from providers import get_embedding_provider, get_llm_provider
from scripture.database import get_db_session

BAD = "bad\ud800text"  # json.dumps writes the unpaired surrogate as a \ud800 escape

CHAT = "/api/v1/chat"
STREAM = "/api/v1/chat/stream"
FINALIZE = "/api/v1/chat/finalize"
CHAT_PATHS = [CHAT, STREAM, FINALIZE]

VALID_TEXT = {
    "en": "I am anxious about tomorrow",
    "it": "Perché sono così triste?",
    "de": "Ich fühle mich überfordert",
    "es": "¿Qué dice la Biblia sobre la esperanza?",
    "fr": "J’ai besoin de réconfort",
    "pt": "Não sei o que fazer",
    "ar": "أنا قلق بشأن الغد",
    "ru": "Мне очень тревожно",
    "zh": "我很担心明天（约翰福音3:16）",
    "hi": "मुझे कल की चिंता है",
    "ko": "내일이 걱정돼요",
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "turnstile_enabled", False)
    for dependency in (get_db_session, get_llm_provider, get_embedding_provider):
        monkeypatch.setitem(app.dependency_overrides, dependency, lambda: AsyncMock())
    return TestClient(app, raise_server_exceptions=False)


def _post(client, path, body):
    """Send ``body`` with every non-ASCII character as a JSON escape."""
    raw = body if isinstance(body, str) else json.dumps(body, ensure_ascii=True)
    return client.post(path, content=raw, headers={"content-type": "application/json"})


def _body(path, **overrides):
    body = {"message": "hello"}
    if path == FINALIZE:
        body |= {"assistant_text": "a reply", "reason": "eof"}
    return body | overrides


def _assert_422(response):
    assert response.status_code == 422, response.text
    detail = json.loads(response.content.decode("utf-8"))["detail"]
    assert detail and all({"type", "loc", "msg"} <= error.keys() for error in detail)
    return detail


def _history(**overrides):
    return [{"role": "assistant", "content": "ok"} | overrides]


FIELDS = {
    "message": {"message": BAD},
    "content": {"conversation_history": _history(content=BAD)},
    "role": {"conversation_history": _history(role=BAD)},
    "follow_ups": {"conversation_history": _history(follow_ups=["fine", BAD])},
    "preferred_translation": {"preferred_translation": BAD},
    "language": {"language": BAD[:5]},
    "session_id": {"session_id": BAD},
}


@pytest.mark.parametrize("path", CHAT_PATHS)
@pytest.mark.parametrize("field", FIELDS)
def test_surrogate_in_chat_text_field_is_422(client, path, field):
    detail = _assert_422(_post(client, path, _body(path, **FIELDS[field])))
    assert any(field in error["loc"] for error in detail)


@pytest.mark.parametrize("field", ["assistant_text", "reason", "message_id", "platform"])
def test_surrogate_in_finalize_only_field_is_422(client, field):
    _assert_422(_post(client, FINALIZE, _body(FINALIZE, **{field: BAD})))


@pytest.mark.parametrize("key", ["extra", BAD])
def test_surrogate_in_extra_finalize_key_is_422(client, key):
    _assert_422(_post(client, FINALIZE, _body(FINALIZE, **{key: BAD})))


@pytest.mark.parametrize("path", CHAT_PATHS)
@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "123", '["a"]', '{"a": 1}'])
def test_non_text_message_is_422(client, path, value):
    body = json.dumps(_body(path, message="X")).replace('"X"', value)
    _assert_422(_post(client, path, body))


def test_fallback_does_not_echo_the_input(client):
    response = _post(client, CHAT, _body(CHAT, preferred_translation=BAD))
    _assert_422(response)
    assert response.content.isascii()
    assert b"bad" not in response.content


@pytest.mark.parametrize(
    "path,body",
    [
        (
            "/api/v1/feedback",
            {
                "message_id": "1",
                "rating": "positive",
                "user_message": BAD,
                "assistant_response": "a",
            },
        ),
        (
            "/api/v1/feedback/contact",
            {"email": "a@example.com", "subject": "bug", "message": BAD},
        ),
        ("/api/v1/church/search", {"location": BAD}),
    ],
)
def test_other_routes_answer_422(client, path, body):
    _assert_422(_post(client, path, body))


@pytest.mark.parametrize(
    "body", [{"message": 5}, {}, [1], {"message": "héllo", "region_override": "é"}]
)
def test_ordinary_422_is_identical_to_fastapi_default(client, monkeypatch, body):
    ours = _post(client, CHAT, body)
    monkeypatch.setitem(
        app.exception_handlers, RequestValidationError, request_validation_exception_handler
    )
    monkeypatch.setattr(app, "middleware_stack", None)  # rebuild with the default handler
    default = _post(client, CHAT, body)
    monkeypatch.setattr(app, "middleware_stack", None)  # and again with ours afterwards

    assert ours.status_code == default.status_code == 422
    assert ours.content == default.content
    assert ours.headers["content-type"] == default.headers["content-type"]


@pytest.fixture
def finalize_service():
    reply = {"verses_cited": [], "resolved_verses": [], "citations": []}
    with patch("routes.chat.ChatService") as service:
        service.return_value.finalize = AsyncMock(return_value=reply)
        yield service.return_value.finalize


@pytest.mark.parametrize("language", VALID_TEXT)
def test_valid_text_in_every_language_is_accepted(client, finalize_service, language):
    text = f"{VALID_TEXT[language]} 🙏"
    body = _body(
        FINALIZE,
        message=text,
        assistant_text=text,
        language=language,
        preferred_translation="kjv",
        conversation_history=_history(content=text, follow_ups=[text]),
    )
    assert "\\ud83d\\ude4f" in json.dumps(body)  # the emoji travels as a surrogate pair

    response = _post(client, FINALIZE, body)

    assert response.status_code == 200, response.text
    request = finalize_service.await_args.args[0]
    assert request.message == text
    assert request.conversation_history[0].follow_ups == [text]


@pytest.mark.parametrize("path", [CHAT, STREAM])
def test_surrogate_region_never_blocks_a_chat_message(client, path):
    received = []

    async def _chat(request, **kwargs):
        received.append(request)
        raise RuntimeError("stop here")

    async def _chat_stream(request, **kwargs):
        received.append(request)
        yield {"type": "done"}

    with patch("routes.chat.ChatService") as service:
        service.return_value.chat = _chat
        service.return_value.chat_stream = _chat_stream
        response = _post(client, path, _body(path, region=BAD[:4], message="I want to die"))

    assert response.status_code != 422
    assert [request.region for request in received] == [None]


FEEDBACK = {
    "message_id": "m",
    "rating": "positive",
    "user_message": "q",
    "assistant_response": "a",
}
CONTACT = {"email": "a@example.com", "subject": "bug", "message": "hello"}


@pytest.mark.parametrize(
    "path,base,field,value",
    [
        ("/api/v1/feedback", FEEDBACK, field, "a\x00b")
        for field in [
            "message_id",
            "comment",
            "user_message",
            "assistant_response",
            "model_used",
            "session_id",
            "reason",
        ]
    ]
    + [
        ("/api/v1/feedback", FEEDBACK, "verses_cited", ["John 3:16", "a\x00b"]),
        ("/api/v1/feedback/contact", CONTACT, "message", "a\x00b"),
        ("/api/v1/feedback/contact", CONTACT, "session_id", "a\x00b"),
    ],
)
def test_nul_in_stored_text_is_422(client, path, base, field, value):
    """PostgreSQL text columns cannot store NUL, so it must not reach the database."""
    detail = _assert_422(_post(client, path, base | {field: value}))
    assert detail[0]["loc"][-1] == field


def test_deeply_nested_input_is_422(client):
    """Echoing it back exceeds the recursion limit, which must not become a 500."""
    depth = 500
    _assert_422(_post(client, CHAT, '{"message":' + "[" * depth + "]" * depth + "}"))


def test_content_filter_ignores_a_malformed_session_id(client):
    """BITB-480's rule: a malformed session ID counts as none, also in the violation log."""
    with patch("utils.security.log_security_violation") as log:
        for session_id, expected in (("x y\n", None), ("good-id", "good-id")):
            response = _post(
                client,
                CHAT,
                {"message": "visit http://spam.example now", "session_id": session_id},
            )
            assert response.status_code == 400
            assert log.call_args.kwargs["session_id"] == expected


def test_unrenderable_telemetry_body_is_still_counted(client):
    """One handler: the BITB-346 metric is recorded even when the BITB-483 fallback answers."""
    path = "/api/v1/client-errors"
    with patch("main._record_telemetry_rejection") as record:
        response = _post(client, path, json.dumps({"message": BAD, "unknown": "\ud800"}))
    _assert_422(response)
    record.assert_called_once_with(path, "invalid_body")
