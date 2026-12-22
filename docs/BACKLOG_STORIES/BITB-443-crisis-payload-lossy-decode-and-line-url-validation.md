---
id: BITB-443
status: done
priority: P2
kind: fix
milestone: R2
size: S
created: 2026-12-19
prs: [1474]
follow_ups: []
depends_on: []
---

# BITB-443: Crisis Card Decodes Per Field and Validates Line Links

Found while building BITB-433 (empty-card fallback).

## Problems

- Android decodes the whole `CrisisResourcesDto` in one step, so one malformed entry in `lines` (or a
  wrong-typed field) fails the decode and the card falls back to empty, losing a valid emergency number
  that was in the same payload. iOS (`CrisisResources.swift`) and web (`normalizeCrisisResources`) are
  lossy per field and keep the valid parts.
- A line's `url` is passed to `ACTION_VIEW` (Android) and `href` (web) without checking it is an http(s)
  URL with a host. Only the card's international link is validated (BITB-433).

## Acceptance criteria

- [x] Android: a payload with one bad `lines` entry (or bad `emergency`) still shows the valid emergency
  number and the other lines; unit test in `EventSourceParserTest` and the Room mapper.
- [x] Android and web: a line `url` that is not http(s) with a host is not rendered as a link; tests on
  both, plus the parity registry evidence.
