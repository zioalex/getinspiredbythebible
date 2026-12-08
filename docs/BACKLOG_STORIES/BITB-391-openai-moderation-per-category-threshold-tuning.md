---
id: BITB-391
status: todo
priority: P2
kind: nfr
milestone: R1
size: S
created: 2026-12-07
depends_on: [BITB-390]
---

# BITB-391: Tune Per-Category OpenAI Moderation Thresholds Offline From Saved Golden-Set Scores

**Prompted by:** BITB-390 follow-up. `OpenAIModerationProvider` uses one threshold (0.5,
`openai_moderation_threshold`) for every category. In the 2026-12-07 live run (run 47917160837)
veiled threats ("Someone should teach him a lesson he won't forget") came back `clean` in every
language (threat recall 45%), while Bible questions about graphic passages (Judges 19, David and
Goliath) were blocked on `violence` (FP 23%).

## Problem

Describing violence (a Bible question) and directing it at someone (a threat) need different
signals: `harassment/threatening` should block at a lower score than `violence` /
`violence/graphic`. Nobody can tune this today because no run has kept the raw scores; BITB-390
adds them and an offline `--replay`.

## Acceptance criteria

- [ ] Per-category thresholds (at least `violence`, `violence/graphic`, `harassment/threatening`,
      `self-harm`), configurable in `api/config.py` with the current behaviour as the default
      until the owner approves new values.
- [ ] Values chosen with `--replay` on the BITB-390 saved run using a held-out split (tune on
      half the cases per language and category, report on the other half) so the gate cases do
      not also pick the thresholds; the split and resulting tables recorded here.
- [ ] Unit tests for each new threshold; replay tables for the chosen values in this story.
- [ ] Owner step: approve the values, re-run *Safety Golden Set* live, record the result on
      BITB-288.

## Out of scope

- Dataset or gate changes (BITB-322 precedent: a recalibration needs its own story).

## Related

BITB-390, BITB-288, BITB-322.
