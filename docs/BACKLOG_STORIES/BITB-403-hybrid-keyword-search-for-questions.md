---
id: BITB-403
status: in-review
priority: P1
kind: fix
milestone: R1
size: M
created: 2026-12-10
depends_on: []
prs: [1412]
follow_ups: [BITB-414, BITB-415]
---

# BITB-403: Make the Keyword Half of Hybrid Search Work for Questions

**Prompted by:** the "Help me find meaning in my suffering" feedback (rated unhelpful), where only
first-person lament Psalms were retrieved (42:11, 40:17, 142:6), not Romans 5:3-5, Romans 8:18,
2 Corinthians 1:3-4 or James 1:2-4.

## Root cause

The keyword part of hybrid search runs `plainto_tsquery('simple', :query_text)` on the raw user
message (`api/scripture/repository.py:422`, also `:264`, `:652`, `:854`). `plainto_tsquery` ANDs
every word and the `simple` config keeps stop-words, so a verse would need "help & me & find &
meaning & in & my & suffering". For a natural-language question the keyword score is effectively
always 0, so ranking is semantic only. The query expansion terms are embedded but never sent to
the keyword search (`api/chat/service.py`).

## Approach

Build the keyword query from the content words and expansion terms, OR-joined
(`websearch_to_tsquery` or a built `to_tsquery` with `|`), and measure with the BITB-139 harness
(the existing `en-016` suffering case expects Romans 5:3-4).

## 11 languages

`simple` has no stemming or stop-word list: de/ru/ar/hi need stop-word handling, zh/ko need
tokenisation. Tests must be parametrized over en, it, de, es, fr, pt, ar, ru, zh, hi, ko.

## Acceptance criteria

- [x] Keyword score is non-zero for topic questions in all 11 languages (integration test, real Postgres; `api/tests/test_hybrid_keyword_integration.py`, verified against Postgres 16 + pgvector, 17 passed)
- [ ] Search eval (`hybrid` config) improves or holds on the full golden set; numbers recorded
- [x] `plainto_tsquery` path kept behind `HYBRID_KEYWORD_OR_QUERY_ENABLED=false` (flag-off test reproduces the old tie)
- [ ] Owner step: run the search eval against a real database (`python scripts/run_search_eval.py --run --config hybrid`) with the flag on and off and record the numbers here (needs a seeded DB; not runnable in the agent sandbox, see BITB-414)

## Implementation notes

- `api/scripture/keyword_query.py` builds a `KeywordQuery` (mode `tsquery` or `substring`, terms
  capped at 12, user words before query-expansion words, deduplicated). Splitting is on whitespace
  and Unicode punctuation/symbol categories, not `\w`, which breaks Devanagari vowel signs.
- `api/scripture/stopwords.py` holds per-language stop-words (function words, request/question
  words, and ubiquitous domain words such as god/lord/bible/verse). Unknown language codes use the
  union of all lists.
- Per language: `ar` strips one-letter clitics and the article, then uses substring mode; `zh`
  removes function phrases/characters and emits overlapping 2-character bigrams (substring mode);
  `ko` strips particles and prefix-matches from 2 syllables; every other `tsquery` language
  prefix-matches words of 4+ characters to absorb inflection.
- The three hybrid builders in `api/scripture/repository.py` take `keyword_query`. `tsquery` mode
  builds one OR tsquery in SQL from the lexemes Postgres' own `simple` parser produces for the
  single bound `:kw_text` parameter (quoted and escaped in SQL), so user text is never
  interpolated and tsquery operators in it are inert. `keyword_query=None` is the old
  `plainto_tsquery` path (flag off, or only stop-words left).
- `ChatService._build_expansion_embeddings` now returns `(extra_embeddings, expanded_text)`; the
  expansion text and detected language reach `search_hybrid` / `search_hybrid_boosted`.
- Correction to the root cause above: `ts_rank` with an AND query is not strictly zero when a
  verse shares two or more words with the question; it just scores function words like content
  words. Questions with little overlap still scored zero, and ranking was dominated by "in",
  "my" and similar.
- Not changed: `search_verses_text` (the explicit AND keyword lookup) and
  `api/search_eval/runner.py` (conflicts with open PR 1409).

## Follow-ups

- BITB-414: pass `language` / `keyword_terms` from the search-eval runner so the harness measures
  the real keyword path (after PR 1409 merges).
- BITB-415: known keyword-query limits (German compounds, Arabic diacritics, Chinese segmentation).
