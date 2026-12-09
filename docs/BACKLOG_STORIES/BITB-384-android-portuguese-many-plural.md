---
id: BITB-384
status: todo
priority: P3
kind: fix
size: XS
created: 2026-12-03
---

# BITB-384: Android Portuguese "many" Plural Reads "1000000 milhões"

**Found by:** the BITB-335 verifier (existing bug, not from that change).

## Problem

`android/app/src/main/res/values-pt/strings.xml` defines `church_finder_found_count` with `quantity="many"` as "%d milhões de igrejas encontradas". In Portuguese, CLDR `many` applies to exact multiples of one million, so 1,000,000 would render as "1000000 milhões de igrejas". Check the other locales for the same pattern.

## Acceptance criteria

- [ ] `many` reads correctly with the raw number (for example "%d de igrejas encontradas").
- [ ] A test covers the `many` form for pt.
