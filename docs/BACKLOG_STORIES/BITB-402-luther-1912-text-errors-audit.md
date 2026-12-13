---
id: BITB-402
status: todo
priority: P2
kind: fix
size: S
created: 2026-12-10
depends_on: []
---

# BITB-402: Fix "wir" → "wird" in Luther 1912 John 8:12 and Audit the Translation Text

**Prompted by:** the Luke 1:79 feedback. The answer quoted John 8:12 as "…sondern **wir** das Licht
des Lebens haben". The model quoted our data exactly: `data/bible/translations/luther1912.json` has
"wir"; Luther 1912 reads "**wird**". Verse grounding (`api/chat/verse_grounding.py`) can never fix an
error in its own source, because a quote that matches the stored text is treated as faithful.

## Approach

1. Fix the JSON and migrate/reload the production rows for that verse.
2. Write an audit script that compares every translation file against a second trusted source and
   reports differences (word-level diff), and run it for Luther 1912 first.
3. Fix any further confirmed errors the same way.

## Acceptance criteria

- [ ] John 8:12 (Luther 1912) reads "wird" in the JSON and in production (regression test on the data file)
- [ ] Audit script documented in `docs/` and run for Luther 1912; findings recorded here
- [ ] Owner step: apply the data migration in production

## Open questions

- Which second source is trustworthy for Luther 1912 (and for the other public-domain translations)?
