---
id: BITB-406
status: todo
priority: P2
kind: feature
size: M
created: 2026-12-10
depends_on: [BITB-403]
---

# BITB-406: More Varied Verse Results (Re-ranking or a Per-Book Cap)

**Prompted by:** the "Help me find meaning in my suffering" feedback. All retrieved verses were
first-person lament Psalms: a first-person question lands closest to short first-person cries, and
nothing spreads results across books. The pool is only 10 verses (`api/config.py`), and neither
`api/scripture/search.py` nor `repository.py` re-ranks for diversity.

## Approach

Try maximal marginal relevance (MMR) re-ranking and/or a per-book cap on the candidate pool, behind a
flag, and measure with the BITB-139 harness across all 11 languages. Ship only if relevance holds
and diversity improves. Builds on BITB-403 (keyword half working) and BITB-018 Phase 3 (re-ranking).

## Acceptance criteria

- [ ] Eval numbers (relevance and a diversity metric) for flag off/on, all 11 languages
- [ ] Decision recorded; flag default set from the numbers
