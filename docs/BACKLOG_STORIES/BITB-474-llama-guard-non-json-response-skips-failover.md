---
id: BITB-474
status: done
priority: P2
kind: fix
milestone: R3
size: XS
created: 2026-12-24
prs: [1556]
depends_on: []
---

# BITB-474: A Non-JSON 200 From Llama Guard Fails the Chat Instead of Failing Over

Found while doing BITB-413. In `api/providers/llama_guard.py`, `_call_model` calls
`response.json()` inside a `try` that only handles `httpx.TimeoutException` and
`httpx.HTTPError`. If OpenRouter answers 200 with a body that is not JSON (for example an HTML
error page), `json.JSONDecodeError` escapes. It is neither an `httpx.HTTPError` nor a
`LlamaGuardResponseError`, so:

- the secondary model is not tried;
- the circuit breaker records no failure, so it never opens for this;
- `ContentSafetyService._check_stage2_llama_guard` does not catch it, so neither OpenAI
  Moderation nor the keyword fallback runs;
- `ChatService.chat()` and `chat_stream()` let it through: `/api/v1/chat` answers 500 ("An error
  occurred processing your request") and `/api/v1/chat/stream` sends an error event with the same
  text.

Reproduced on 2026-12-24 with a mocked `httpx` post returning 200 `<html>` through the provider,
`ContentSafetyService.check()`, `chat()` and `chat_stream()`; one call to the primary model was
made each time. The route responses are read from `api/routes/chat.py`. Not observed in
production logs (not checked).

## Acceptance criteria

- [x] A non-JSON 200 is treated as a malformed response: secondary model, breaker and ML failover
  apply
- [x] Tests through the provider and through `chat()` and `chat_stream()`

## Resolution

`_call_model` turns any body that cannot be decoded as JSON (HTML, empty, truncated, invalid
UTF-8, nested too deeply) into `LlamaGuardResponseError` (`malformed_response`), which the existing handlers already
send to the secondary model, the breaker and the ML failover. The warning it logs names the status
code and content type, never the body.
