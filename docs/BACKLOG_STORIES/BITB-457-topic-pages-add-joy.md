---
id: BITB-457
status: todo
priority: P2
kind: feature
milestone: R3
size: S
created: 2026-12-20
depends_on: [BITB-301]
---

# BITB-457: Add the Thirteenth Topic, "Joy", to the Topic Landing Pages

**Prompted by:** BITB-301 shipped 12 topic pages; the topic table has 13.

## Problem

`scripts/migrations/004_add_topic_boosting_schema.sql` seeds thirteen topics: anxiety, peace,
forgiveness, anger, loneliness, trust, fear, hope, love, grief, guidance, patience **and `joy`**.
BITB-301 shipped the first twelve (`frontend/content/topics.json`, `Topics.topics.*` in all 11
`frontend/messages/*.json`). `joy` has no landing page, so "Bible verses about joy" is not
reachable from search, the footer index or the sitemap.

## Requirements

1. Add `joy` to `frontend/content/topics.json` with 10-15 curated references.
2. Add `Topics.topics.joy.{name,h1,metaDescription,intro}` in all 11 locales (same rules as BITB-301:
   metaDescription 120-155 characters, intro 2-3 warm sentences, pt-PT for `pt`).
3. Validate every reference with `frontend/scripts/validate-topics.mjs` against all translations.
4. Sitemap: the slug list is derived from `topics.json`, so +11 URLs appear automatically; update the
   count assertion in `frontend/src/app/sitemap.test.ts` (143 -> 154).

## Acceptance criteria

- [ ] `/<locale>/topics/joy` renders in all 11 locales with scripture in the locale's translation
- [ ] `joy` is in the index, the sitemap (154 URLs) and the "other topics" navigation
- [ ] Message-parity tests (`src/test/topics-messages.test.ts`) pass for the new slug
- [ ] **Owner step:** review the joy verse list from the validation table
