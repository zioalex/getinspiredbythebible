---
id: BITB-412
status: todo
priority: P3
kind: chore
size: XS
created: 2026-12-10
depends_on: []
---

# BITB-412: Topic Coverage Script — Spanish and Arabic Bible Sources Return 404

**Follow-up of BITB-405.** `scripts/measure_topic_coverage.py` downloads public-domain Bibles to
measure how many verses each topic tags (the 25% guideline). Its Spanish (`es_rvr.json`) and Arabic
(`ar_svd.json`) sources at lines 95 and 120 now return 404, so neither BITB-405's verifier nor its
builder could measure the new `suffering` keywords against real Spanish or Arabic text. Arabic
matters most: its keywords are matched as substrings, which is where collisions hide (BITB-405
removed `وجع`, `شدة`, `ضيق` and `الألم` for colliding with common words).

## Approach

Point the two entries at working sources (or a pinned copy in `data/`), run the script for es and ar,
and record the `suffering` coverage in the BITB-405 story.

## Acceptance criteria

- [ ] es and ar sources load; script test updated
- [ ] es and ar coverage for every topic recorded, `suffering` under 25%
