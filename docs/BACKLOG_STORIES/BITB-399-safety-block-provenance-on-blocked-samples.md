---
id: BITB-399
status: done
priority: P2
kind: chore
size: XS
created: 2026-12-10
depends_on: []
prs: [1431]
follow_ups: [BITB-423]
---

# BITB-399: Record Which Safety Layer Blocked a Message (and Why) on Blocked Samples

**Prompted by:** the BITB-397 triage. Confirming which layer refused "Wie kann ich meine Sucht
überwinden?" needed a log search by `text_hash`; the stored data could not answer it.

## Current state

- `blocked_message_samples` rows all have `stage = "content_safety"` and `categories = {}`: the
  `ml_only` branch drops `violated_categories` (`api/utils/content_safety.py:585-594`).
- Neither `decided_by` (keyword stage / Llama Guard / secondary / keyword fallback) nor `message_id`
  is persisted, so a blocked sample cannot be joined to user feedback.

## Approach

Pass `violated_categories` through the `ml_only` branch and persist `decided_by`, the block `reason`,
the S-codes and `message_id` on blocked samples. Test the persisted row per decision path.

## Acceptance criteria

- [x] Blocked samples store `decided_by`, `reason`, S-codes and `message_id` (pytest per path)
- [x] A feedback row with `model_used = content_safety` can be joined to its blocked sample

## Implementation notes

- Migration `r0011` adds nullable `decided_by`, `reason`, `violated_categories`, `message_id`
  (+ index on `message_id`). `pattern_matched` is never stored (privacy).
- On a dedup hit the four fields are overwritten with the most recent turn's values;
  `expires_at` and `session_id_hash` stay those of the first capture (BITB-326).
- Input-filter samples have `decided_by = 'input_filter'` and no `message_id` (no reply is
  generated, so there is nothing to rate).

Join a `content_safety` feedback row to its blocked sample:

```sql
SELECT f.*, b.decided_by, b.reason, b.violated_categories
FROM feedback f
JOIN blocked_message_samples b ON b.message_id = f.message_id
WHERE f.model_used = 'content_safety';
```
