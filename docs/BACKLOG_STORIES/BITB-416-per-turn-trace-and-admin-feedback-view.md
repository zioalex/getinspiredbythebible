---
id: BITB-416
status: todo
priority: P1
kind: nfr
milestone: R3
size: M
created: 2026-12-12
depends_on: [BITB-398]
---

# BITB-416: Per-Turn Trace Joined to Feedback, and Admin Feedback View

**Split from:** BITB-398 (steps 3 and 4). BITB-398 completes the client-side metadata
(`verses_cited`, `model_used`, `response_time_ms`, `session_id`) on web and Android. The server
still keeps no per-turn record keyed by `message_id`, so a negative rating cannot be traced to the
retrieval mode, intent or safety decision that produced the answer.

## Approach

1. Record a small per-turn trace keyed by `message_id`: model, retrieval mode, top-k references,
   intent, safety `decided_by`. No message text, so it stays small and low-sensitivity.
2. Join the trace to the feedback row when feedback arrives, so the server does not depend on what
   the client remembers.
3. Show the joined fields in the admin feedback view.

## Acceptance criteria

- [ ] Per-turn trace stored per `message_id` and joined to feedback, within the BITB-329 retention (pytest)
- [ ] Admin feedback view shows the joined fields
- [ ] Owner step: retention for the trace is decided (see open question) before it is enabled

## Open questions

- **Owner decision needed:** is a server-side per-turn trace acceptable under the BITB-329
  retention limits, and for how long is it kept? (Feedback text is kept 30 days and the rating
  90 days; a trace that outlives either needs an explicit decision.) Nothing is built until this
  is answered.
