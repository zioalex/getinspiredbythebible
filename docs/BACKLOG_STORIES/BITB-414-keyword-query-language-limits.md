---
id: BITB-414
status: todo
priority: P3
kind: nfr
size: M
created: 2026-12-12
depends_on: [BITB-403]
---

# BITB-414: Keyword Query Limits for German, Arabic and Chinese

**Prompted by:** BITB-403 documented limits of the content-word keyword query
(`api/scripture/keyword_query.py`).

- German compounds are not split, so "Leidenszeit" does not match "Leid".
- Arabic diacritics are stripped from the query only; a diacritized verse text will not match a
  plain-typed term in substring mode.
- Chinese uses character bigrams, not a word segmenter, so bigrams spanning a word boundary add
  noise.

## Approach

Measure each with the BITB-139 harness first; fix only where the golden set shows a loss
(for example normalising Arabic in SQL or a dictionary-based German decompounder). Tests must be
parametrized over all 11 languages.

## Acceptance criteria

- [ ] Measured impact recorded per limit before any fix
- [ ] Fixes (if any) covered by cross-language tests
