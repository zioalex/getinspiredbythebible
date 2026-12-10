---
id: BITB-403
status: todo
priority: P1
kind: fix
size: M
created: 2026-12-10
depends_on: []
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

- [ ] Keyword score is non-zero for topic questions in all 11 languages (integration test, real Postgres)
- [ ] Search eval (`hybrid` config) improves or holds on the full golden set; numbers recorded
