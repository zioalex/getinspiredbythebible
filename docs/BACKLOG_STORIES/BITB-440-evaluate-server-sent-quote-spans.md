---
id: BITB-440
status: todo
priority: P3
kind: spike
size: S
created: 2026-12-18
prs: []
follow_ups: []
depends_on: [BITB-437]
---

# BITB-440: Evaluate Server-Sent Quote Spans for Quote Colouring

BITB-437 colours quoted scripture on iOS with a hand-written quote-pair scanner. Evaluate having the backend mark the quote positions in its response instead (an API and contract change), so all three clients colour exactly what the server grounded. Result: a short decision record.

