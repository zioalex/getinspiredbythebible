---
id: BITB-399
status: todo
priority: P2
kind: chore
size: XS
created: 2026-12-10
depends_on: []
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

- [ ] Blocked samples store `decided_by`, `reason`, S-codes and `message_id` (pytest per path)
- [ ] A feedback row with `model_used = content_safety` can be joined to its blocked sample
