---
id: BITB-495
status: todo
priority: P3
kind: nfr
milestone: R3
size: XS
created: 2026-12-26
---

# BITB-495: Feedback With an Out-of-Range Response Time Is Refused, Not a Server Error

**Prompted by:** BITB-483 verification.

## Problem

`FeedbackRequest.response_time_ms` (`api/feedback/models.py`) accepts any integer, but the database
column is a 32-bit integer. A larger value (seen with 2^40) makes the save fail, and `/feedback`
answers 500. Only that request is affected, and no client is known to send such a value.

## Acceptance criteria

- [ ] A value outside 0 to 2147483647 never gives a 500. Decide between a 422 and storing nothing for
      this field; the second keeps the user's feedback.
- [ ] A test for values just inside and outside the range.
- [ ] If the schema changes, `docs/parity/openapi.json` is regenerated.
