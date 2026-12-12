---
id: BITB-414
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-12
depends_on: [BITB-403]
---

# BITB-414: Search Eval Runner Must Pass Language and Expansion Terms to Hybrid Search

**Prompted by:** BITB-403. `api/search_eval/runner.py` calls `search_hybrid` /
`search_hybrid_boosted` without the new `language` and `keyword_terms` parameters, so the BITB-139
harness still measures the keyword half without stop-word removal and expansion (a `None`
language uses the union stop-word list, which is a close but not exact match).

## Approach

After PR 1409 (which also edits the runner) merges, pass each case's language and, when the
runner expands queries, the expansion text. Then run `--config hybrid` with
`HYBRID_KEYWORD_OR_QUERY_ENABLED` on and off against a seeded database and record both in
BITB-403.

## Acceptance criteria

- [ ] Runner passes `language` (and `keyword_terms` when it expands)
- [ ] Unit test asserts the arguments reach the search service
- [ ] Owner step: eval numbers for flag on/off recorded on BITB-403
