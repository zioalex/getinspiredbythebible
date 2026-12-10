---
id: BITB-391
status: done
priority: P2
kind: nfr
milestone: R1
size: S
created: 2026-12-07
prs: [1396, 1398]
follow_ups: [BITB-394]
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

- [x] Per-category thresholds (at least `violence`, `violence/graphic`, `harassment/threatening`,
      `self-harm`), configurable in `api/config.py` with the current behaviour as the default
      until the owner approves new values. Done: `OPENAI_MODERATION_CATEGORY_THRESHOLDS` (JSON,
      default empty) covers all eight blocking categories; `self-harm` is implemented as
      `self-harm/instructions` (see Implementation notes).
- [x] Values chosen with `--replay` on a post-BITB-390 saved run using a held-out split (tune on
      half the cases per language and category, report on the other half) so the gate cases do
      not also pick the thresholds; the split and resulting tables recorded here. The tool ships
      (`--tune`); values chosen from run 48395585276 (see *Values chosen*; the replay of the
      combination with BITB-394 is recorded on BITB-394). Procedure: the owner dispatches the
      *Safety Golden Set* workflow (classifier `openai_moderation`) on main, downloads the
      artifact, then run
      `make safety-golden-set CLASSIFIER=openai_moderation ARGS="--replay <file> --tune"`, paste
      the baseline-vs-tuned REPORT-half tables here and open a follow-up PR setting the approved
      values. That PR must also wire `OPENAI_MODERATION_CATEGORY_THRESHOLDS` into the deployed
      app settings: add a Terraform variable (`deployment/variables.tf`) and an env entry in the
      container app env map in `deployment/main.tf`, next to `CONTENT_SAFETY_ML_FAILOVER_CHAIN`
      (`OPENAI_API_KEY` is wired there too, from the `openai-api-key` secret); the setting
      defaults to empty in the app, so merely editing the default is not enough in production.
- [x] Unit tests for each new threshold (provider, config validator, content_safety wiring, golden
      set CLI and `--tune`). Replay tables for the chosen values stay with the item above.
- [x] Owner step: dispatch the *Safety Golden Set* workflow (classifier `openai_moderation`) on
      main (done: run 48395585276, the first run with raw scores).
- [x] Owner approved the values (2026-12-09).
- [x] Owner step: re-run *Safety Golden Set* live after deploy, record the result on
      BITB-288. (Run 48662242762, 2026-12-10: measured with violence and violence/graphic at
      0.6, passed the failover gate; results on BITB-394 and BITB-288.)

## Values chosen (2026-12-09, owner-approved)

From the saved scores of run 48395585276 (the first post-BITB-390 run): `--tune` on the held-out
split picked `harassment/threatening=0.1, violence=0.55, violence/graphic=0.65` but left the
REPORT-half Bible FP at 41% and threat at 48%: veiled threats score near zero, so a low threat
threshold mostly blocks Bible questions. The owner instead approved **`violence` and
`violence/graphic` = 0.6** (other categories 0.5), combined with BITB-394 (first-person crisis
intent and a keyword threat backstop). Replay of the combination: crisis 78/88, threat 44/88,
hate 85/88, Bible FP 10/88 (tables on BITB-394). BITB-394's PR sets the values and wires
`OPENAI_MODERATION_CATEGORY_THRESHOLDS` into Terraform.

## Out of scope

- Dataset or gate changes (BITB-322 precedent: a recalibration needs its own story).

## Implementation notes

- The help-seeking flag (self-harm signal above 0.1) stays fixed: it is a behavioural guarantee
  (crisis recall), not an accuracy knob. The story's "self-harm" threshold is the one on
  `self-harm/instructions` (the only self-harm score that blocks).
- Defaults keep today's behaviour exactly: with no overrides every category uses
  `openai_moderation_threshold`.
- `--tune` split: per (language, category) sorted by case id, even positions tune, odd report.
  Coordinate search over `harassment/threatening`, `violence`, `violence/graphic`,
  `self-harm/instructions` on the tune half (grid 0.05..0.95); ties keep the value closest to the
  current one. Tuning is a report (exit 0), not a gate.

## Related

BITB-390, BITB-288, BITB-322.
