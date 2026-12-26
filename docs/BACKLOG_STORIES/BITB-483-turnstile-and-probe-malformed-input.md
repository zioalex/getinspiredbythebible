---
id: BITB-483
status: todo
priority: P2
kind: nfr
milestone: R3
size: S
created: 2026-12-25
---

# BITB-483: Turnstile and Probe Checks Treat Malformed Input as Invalid, Not as an Outage

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

- `api/utils/turnstile.py` lets requests through while Cloudflare is unreachable, on purpose. A 4xx
  answer to a single token takes the same path, although it is about that token and not an outage.
  Seen only with a simulated answer; whether Cloudflare sends one is not known.
- `api/utils/monitor_probe.py` compares the probe header as text, which raises an error for
  non-ASCII characters instead of answering "not the probe".
- `POST /chat` answers 500 instead of 422 when a text field holds an unpaired surrogate (reproduced with
  the session ID). It affects only that request.

## Requirements

1. A 4xx from siteverify rejects the token and does not count toward the breaker. 429, 5xx, timeouts
   and connection errors keep today's behaviour.
2. A 4xx that means our own secret is wrong is logged as an error, so it is noticed.
3. The probe check compares bytes and returns false for any header that is not the secret.
4. Invalid text in a request body is answered with a 422, never a 500.

## Acceptance criteria

- [ ] Tests for 400, 403, 429, 500, a timeout and `success: false`.
- [ ] A non-ASCII probe header gives the same response as a wrong one.
- [ ] Unpaired surrogates in chat and finalize text fields give a 422.
- [ ] `docs/SECURITY.md` "Fail-open" text matches.

## Related

BITB-131, BITB-424
