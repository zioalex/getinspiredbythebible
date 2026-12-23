---
id: BITB-398
status: done
priority: P1
kind: nfr
milestone: R2
size: M
created: 2026-12-10
prs: [1413, 1482]
follow_ups: [BITB-416]
depends_on: []
---

# BITB-398: Complete Feedback Metadata So Bad Answers Can Be Traced (Web + Android)

**Prompted by:** the 2026-12-09 triage of user feedback. Rows arrive with `verses_cited`,
`model_used`, `response_time_ms` and `session_id` all null, so a negative rating cannot be traced
back to the model, the retrieved verses or the safety decision that produced the answer.

## Current state

- **Android** sends only `message_id`, `rating`, `user_message`, `assistant_response`, `comment` and
  `reason` (`android/app/src/main/kotlin/org/voxquieta/app/data/remote/models/FeedbackRequestDto.kt`,
  built in `ChatViewModel.kt`). `verses_cited`, `model_used`, `response_time_ms` and `session_id` are
  therefore **always** null for Android feedback.
- **Web** sends `verses_cited` and `model_used` (`frontend/src/app/[locale]/ChatIsland.tsx:1154`) but
  never `response_time_ms` or `session_id`.
- The API accepts and stores all four (`api/feedback/models.py:46-47,106-113`).
- The server keeps no per-turn record keyed by `message_id` (model, retrieval mode, top references,
  intent, safety decision), so even complete client metadata would not say *why* an answer was bad.

## Approach

1. Android: add the four fields to `FeedbackRequestDto` and fill them from the message state.
2. Web: add `response_time_ms` and `session_id`.
3. Preferred, server side: record a small per-turn trace keyed by `message_id` (model, retrieval mode,
   top-k references, intent, safety `decided_by`) and join it when feedback arrives, so the server
   does not depend on what the client remembers. Retention must follow BITB-329.
4. Show the joined fields in the admin feedback view.

## Acceptance criteria

- [x] Android feedback carries `verses_cited`, `model_used`, `response_time_ms`, `session_id` (JVM test)
- [x] Web feedback carries `response_time_ms`, `session_id` (Vitest)
- [ ] Per-turn trace joined to feedback by `message_id`, within BITB-329 retention (pytest) (moved to BITB-416)
- [ ] Admin feedback view shows the joined fields (moved to BITB-416)

## Open questions

- Is a server-side per-turn trace acceptable under the BITB-329 retention limits, and for how long?

## Follow-ups

- The server-side per-turn trace (approach step 3) and the admin feedback view (step 4) are split
  to **BITB-416**, because they depend on an owner retention decision. This story ships the
  client-side metadata only (Android + web).
