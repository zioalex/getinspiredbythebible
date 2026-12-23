---
id: BITB-469
status: todo
priority: P2
kind: fix
milestone: R3
size: M
created: 2026-12-23
prs: []
follow_ups: []
depends_on: []
---

# BITB-469: Portuguese Topic Keywords Miss the Old Spelling of the Production Bible

## Problem

The production seeding on 2026-12-22 tagged `suffering` on 42 of 31,101 verses (0.1%) of `almeida`;
BITB-405 had measured 0.88%, and other languages came out between 0.4% and 1.2%.

The cause is the text. Production's `almeida` (from getbible) uses pre-reform spelling, for example
Romans 8:18: "as **afflicções d'este** tempo presente ... a **gloria** que em nós ha de ser
revelada", and `Christo` in 1 Peter 5:10. The keywords in `api/chat/topics.py` use modern spelling
(`aflição`, `aflições`). The coverage script measures a different, modern edition (`pt_aa.json`,
which reads "as aflições deste tempo"), and its note wrongly says that matches production.

Other Portuguese topics are probably affected too (`almeida` had the lowest overall tag rate of the
Latin-script translations, 10.0%). Users also see this old spelling in quoted verses, and keyword
search may miss for the same reason (not checked).

## Decision needed (owner)

Keep this edition and match its spelling (keyword variants or normalisation), or replace it with a
modern-spelling Portuguese translation whose licence allows it (reload and new embeddings).

## Acceptance Criteria

- [ ] Owner step: choose between matching the old spelling and replacing the edition
- [ ] All Portuguese topics tag the production text at rates comparable to the other languages
- [ ] A test uses verses in the production spelling
- [ ] `scripts/measure_topic_coverage.py` measures the edition production loads, or says it does not
- [ ] The other 10 languages checked for the same source mismatch
