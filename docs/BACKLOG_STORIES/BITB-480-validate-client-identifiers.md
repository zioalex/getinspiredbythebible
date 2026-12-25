---
id: BITB-480
status: done
priority: P0
kind: nfr
milestone: R2
size: S
created: 2026-12-25
prs: [1500]
follow_ups: [BITB-481, BITB-482, BITB-483, BITB-484, BITB-485, BITB-486, BITB-487]
---

# BITB-480: Client-Supplied IDs Are Checked Before the Rate Limiter and SQL See Them

## Problem

Two identifiers that clients send were used before anything checked their format:

- the session ID went from the raw request body into the shared rate limiter, where values the
  database rejects were counted as a database outage;
- the request ID went from a header into logs and into the comment that tags each SQL statement.

## Requirements

1. One allowlist per identifier, in one place (`api/utils/identifiers.py`). The chat request models
   and the rate limiter use the same session ID rule.
2. A malformed session ID counts as no session ID: the per-IP limit still applies.
3. A malformed request ID is replaced by a generated one, and is never made part of a statement.
4. A value the database rejects never counts toward the rate limiter's circuit breaker. Real store
   failures still do, and the limiter still refuses requests during a real outage.
5. The crisis-resources lookup does not depend on the database or on the chat limiter.

## Acceptance criteria

- [x] Malformed session IDs (wrong type, characters or length) from one caller leave chat and the
      crisis lookup working for everyone else, tested against a real Postgres.
- [x] A malformed `X-Request-ID` is replaced by a UUID; a well-formed one is kept.
- [x] The SQL tag is left out for any ID outside the allowlist.
- [x] The crisis lookup answers in all 11 languages with the database unavailable and the chat
      limiter refusing requests, and still has a per-IP limit.
- [x] Persistent store errors other than rejected values still make the limiter refuse requests.
- [x] `docs/SECURITY.md` and `docs/TROUBLESHOOTING.md` describe the new behaviour.

## Out of scope

The request ID stays in the SQL comment, now allowlisted. Removing it makes statement texts
repeat, which changes how Postgres plans the vector searches, so it is measured first (BITB-487).

## Follow-ups

- BITB-481: the app uses a limited database login
- BITB-482: rate limits that hold for IPv6, and a total ceiling on paid endpoints
- BITB-483: Turnstile and probe checks handle malformed input
- BITB-484: short-lived deploy login and pinned actions
- BITB-485: browser security headers and safe outside content
- BITB-486: agent server and local Docker exposure
- BITB-487: request ID out of SQL, and a linter for hand-written SQL
