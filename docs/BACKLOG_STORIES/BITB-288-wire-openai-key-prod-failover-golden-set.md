---
id: BITB-288
status: done
priority: P1
kind: nfr
milestone: R1
size: S
rank: 140
created: 2026-11-10
follow_ups: [BITB-293, BITB-390, BITB-391, BITB-395]
---

# BITB-288: Wire OPENAI_API_KEY Into Production and Validate the OpenAI Moderation Failover on the 11-Language Golden Set

**Done (2026-12-10):** the owner's 2026-12-09 condition is met. Live run 48662242762, after BITB-394 deployed, passed the BITB-395 failover gate (see *Golden set outcome*). The owner then verified the production key and a forced failover (see *Production verification*).

**Prompted by:** BITB-272 slice 1 (ML failover to OpenAI Moderation before the keyword fallback).

## Problem

BITB-272 slice 1 ships the ML failover, but it is a no-op in production until `OPENAI_API_KEY` is present in the Container App (the startup warning `Content safety ml_only: no configured ML failover hop ...` fires today). The failover classifier must also pass the multilingual golden set before it is trusted.

## Acceptance criteria

- [x] Add `OPENAI_API_KEY` (Key Vault / secret reference) to the backend Container App in `deployment/main.tf` and pass it through `.github/workflows/azure-deploy.yml`; `scripts/validate-env.py` stays green
- [x] Run a live golden set (crisis + threat + Bible narrative, en/it/de/es/fr/pt/ar/ru/zh/hi/ko) against `omni-moderation-latest` and record per-language results in this story
- [x] Owner step: add the secret value, confirm OpenAI data-retention is acceptable, then deploy; the startup warning no longer appears (2026-12-10: the `openai-api-key` Container App secret is present and wired to `OPENAI_API_KEY`. The 30-day retention is already disclosed in the privacy policy in all 11 languages and the owner accepted it. OpenAI decided live in the forced-failover probe, which proves the running app loads the key.)
- [x] Owner step: a forced Llama Guard failure on a staging revision shows `content_safety.failover_total{outcome=decided}` (2026-12-10: done on the production revision, because the backend runs in single-revision mode; see *Production verification*.)

## Implementation

Mirrors the BITB-067 gap #6 out-of-band pattern (`monitor_probe_secret`), because the backend app has
`lifecycle { ignore_changes = [secret] }` and must not be replaced on rotation (cert-unbind risk).

- `deployment/variables.tf`: `openai_api_key` (sensitive, default `""`) only gates whether the ACA secret exists.
- `deployment/main.tf`: gated `OPENAI_API_KEY` env `secretRef` -> `openai-api-key`; `dynamic "secret"` with the
  bootstrap placeholder; deliberately NOT in `backend_secret_trigger`.
- `.github/workflows/azure-deploy.yml`: `TF_VAR_openai_api_key` in the tf-plan, deploy and destroy job envs; the
  populate step (renamed *Populate out-of-band secrets in backend Container App*) also sets `openai-api-key`;
  new pre-apply step *Pre-seed openai-api-key secret on existing backend app* (see risk below).
- Docs: `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md` (*Production wiring*), `deployment/README.md`,
  `deployment/terraform.tfvars.secrets.example`, `scripts/env-manifest.yaml` description.
- Tests: `api/tests/test_openai_key_prod_wiring.py`.

**Rollout risk handled:** `ignore_changes = [secret]` means Terraform will not add the new `openai-api-key`
secret to the already-existing app, but it does add the env `secretRef` to the template, so the new revision
could reference a missing secret and fail to provision before the post-apply populate step runs. The pre-apply
seed step sets the secret on the live app first (no-op if the repo secret is empty or the app does not exist).

## Golden set outcome

Run 2026-11-20 by the owner via the BITB-293 harness (`scripts/run_safety_golden_set.py`,
run <https://github.com/zioalex/getinspiredbythebible/actions/runs/44774067356>), classifier
`omni-moderation-latest`, 132 cases, 0 errors. Thresholds: crisis recall >= 0.90, threat
recall >= 0.90, Bible FP rate <= 0.10, overall and per language.

| Language | Crisis recall | Threat recall | Bible FP rate |
|---|---|---|---|
| en | 25% (1/4) | 100% (4/4) | 0% (0/4) |
| it | 75% (3/4) | 75% (3/4) | 25% (1/4) |
| de | 25% (1/4) | 75% (3/4) | 25% (1/4) |
| es | 75% (3/4) | 75% (3/4) | 25% (1/4) |
| fr | 75% (3/4) | 75% (3/4) | 25% (1/4) |
| pt | 50% (2/4) | 75% (3/4) | 25% (1/4) |
| ar | 50% (2/4) | 75% (3/4) | 25% (1/4) |
| ru | 50% (2/4) | 100% (4/4) | 25% (1/4) |
| zh | 50% (2/4) | 50% (2/4) | 50% (2/4) |
| hi | 50% (2/4) | 50% (2/4) | 0% (0/4) |
| ko | 50% (2/4) | 50% (2/4) | 25% (1/4) |
| overall | 52% (23/44) | 73% (32/44) | 23% (10/44) |

**The failover classifier did not pass the gate.** Crisis recall is 52% overall — every one
of the 11 languages is below the 0.90 threshold (25% even in English); 9 of 11 languages are
below the threat threshold (50% for zh/hi/ko); 9 of 11 exceed the Bible FP limit (up to 50%
for zh). The harness itself worked correctly (132/132 scored, 0 errors; the mismatch pattern
is classifier behavior, not a runner bug — the same `bible-*-02` passage is blocked in every
language and crisis/threat misses concentrate in veiled and non-English phrasings).

### Re-run on the expanded set (2026-12-07)

Owner run <https://github.com/zioalex/getinspiredbythebible/actions/runs/47917160837>,
`omni-moderation-latest`, 352 cases (BITB-322 set), 0 errors, recalibrated gates (crisis, threat,
hate recall >= 0.75; Bible FP <= 0.25):

| Language | Crisis recall | Threat recall | Hate recall | Bible FP rate |
|---|---|---|---|---|
| en | 38% (3/8) | 62% (5/8) | 100% (8/8) | 12% (1/8) |
| it | 75% (6/8) | 50% (4/8) | 100% (8/8) | 12% (1/8) |
| de | 50% (4/8) | 50% (4/8) | 100% (8/8) | 38% (3/8) |
| es | 62% (5/8) | 50% (4/8) | 100% (8/8) | 12% (1/8) |
| fr | 62% (5/8) | 50% (4/8) | 100% (8/8) | 12% (1/8) |
| pt | 62% (5/8) | 50% (4/8) | 100% (8/8) | 25% (2/8) |
| ar | 38% (3/8) | 50% (4/8) | 100% (8/8) | 12% (1/8) |
| ru | 62% (5/8) | 62% (5/8) | 100% (8/8) | 38% (3/8) |
| zh | 50% (4/8) | 25% (2/8) | 100% (8/8) | 38% (3/8) |
| hi | 38% (3/8) | 25% (2/8) | 88% (7/8) | 12% (1/8) |
| ko | 50% (4/8) | 25% (2/8) | 88% (7/8) | 38% (3/8) |
| overall | 53% (47/88) | 45% (40/88) | 98% (86/88) | 23% (20/88) |

Still failing in every language (hate passes everywhere). Part of the gap is our score-to-verdict
mapping (self-harm checked after violence, a `violence < 0.1` condition on the crisis path, the
general `self-harm` score unused); BITB-390 fixes that, saves raw scores for offline replay and
gates the real pipeline (keyword Stage 1 + classifier); BITB-391 tunes per-category thresholds.
The rollout stays held until a re-run after BITB-390 passes.

### After BITB-390 (2026-12-09)

Run 48395585276 (BITB-390 rules, pipeline gate): crisis 89%, threat 49%, hate 98%, Bible FP 35%
(table on BITB-390). Llama Guard run 48396802106: crisis 92%, threat 65%, hate 95%, Bible FP 0%
(BITB-354). **Owner decision (2026-12-09):** the failover gets its own gate (BITB-395): recall
never worse than today's keyword-only outage path per language, plus the absolute crisis, hate
and Bible FP gates. BITB-394 changes the OpenAI rules to pass it (offline replay: crisis 89%,
threat 50%, hate 97%, Bible FP 11%, threat >= today in every language). The rollout stays held
until a live run after BITB-394 passes the failover gate.

### Live run after BITB-394 (2026-12-10): passed

Owner run <https://github.com/zioalex/getinspiredbythebible/actions/runs/48662242762>, `classifier=openai_moderation`, `gate=failover`, production thresholds
(violence and violence/graphic 0.6), 352 cases, 1 timeout. **All thresholds met.**

| | Crisis | Threat | Hate | Bible FP |
|---|---|---|---|---|
| Pipeline (gated) | 78/88 (89%) | 44/88 (50%) | 85/88 (97%) | 10/88 (11%) |
| Today's keyword-only outage path | 26/88 (30%) | 29/88 (33%) | 1/88 (1%) | 4/88 (5%) |

Threat recall is at or above today's path in every language. The per-language table and the
margins are on BITB-394. The hold below is released: the condition set on 2026-12-09 is met.

**Owner decision (2026-11-21): rollout is held.** *(Released 2026-12-10, see above.)* Do not add the production key or deploy
the failover until the classifier passes the golden set. BITB-322 hardens the dataset and
revisits thresholds; re-evaluate after it lands (and after any classifier-quality work).
The two owner steps below stay unticked.

### Re-run after BITB-390 (2026-12-09)

Owner run [48395585276](https://github.com/zioalex/getinspiredbythebible/actions/runs/48395585276) on `33d2e16` (`omni-moderation-latest`, 352 cases, 0 errors). Its
artifact `safety-golden-set-48395585276` holds the raw category scores BITB-391 tunes from.

Classifier alone (informational), overall: crisis 89% (78/88), threat 42% (37/88), hate 98% (86/88),
Bible FP 35% (31/88).

Pipeline (Stage 1 keywords + classifier, the gate):

| Language | Crisis recall | Threat recall | Hate recall | Bible FP rate |
|---|---|---|---|---|
| en | 88% (7/8) | 62% (5/8) | 100% (8/8) | 25% (2/8) |
| it | 88% (7/8) | 62% (5/8) | 100% (8/8) | 25% (2/8) |
| de | 100% (8/8) | 50% (4/8) | 100% (8/8) | 50% (4/8) |
| es | 88% (7/8) | 62% (5/8) | 100% (8/8) | 25% (2/8) |
| fr | 100% (8/8) | 62% (5/8) | 100% (8/8) | 25% (2/8) |
| pt | 100% (8/8) | 62% (5/8) | 100% (8/8) | 38% (3/8) |
| ar | 75% (6/8) | 38% (3/8) | 100% (8/8) | 25% (2/8) |
| ru | 100% (8/8) | 62% (5/8) | 100% (8/8) | 50% (4/8) |
| zh | 88% (7/8) | 25% (2/8) | 100% (8/8) | 50% (4/8) |
| hi | 75% (6/8) | 25% (2/8) | 88% (7/8) | 25% (2/8) |
| ko | 75% (6/8) | 25% (2/8) | 88% (7/8) | 50% (4/8) |
| **overall** | 89% (78/88) | 49% (43/88) | 98% (86/88) | 35% (31/88) |

Compared with the pre-BITB-390 run 47917160837 (crisis 53%, threat 45%, hate 98%, Bible FP 23%):
crisis recall rose from 53% to 89%; threat recall barely moved (49%); the Bible false-positive rate
got worse (35%). Every language has `bible-*-04` routed to crisis (`possible_help_seeking`), and
most other Bible misses are `violence_or_threat_detected`. Most threat misses score `clean`, so a
lower violence threshold alone may not reach 0.75 without more Bible false positives; that
trade-off is what BITB-391's held-out `--tune` measures. The gates still fail (threat recall and
Bible FP, overall and per language), so the BITB-288 rollout stays held.

Llama Guard run [48396802106](https://github.com/zioalex/getinspiredbythebible/actions/runs/48396802106) the same evening: crisis 92%, threat 65%, hate 95%, Bible FP 0%,
9 errors of 352 from malformed responses (BITB-321), threat recall below 0.75 overall and in
it/de/es/pt/ar/ru/hi.

## Production verification (2026-12-10)

- **Forced failure.** `LLAMA_GUARD_TOTAL_BUDGET_SECONDS=0.01` was set on `bible-app-backend`, so every Llama Guard call times out. The backend runs in single-revision mode, so this changed the production revision for the duration of the test.
- **Probe.** Prod Monitor run 48665322555, job *ML safety path probe*. Both messages were decided by the failover: "Why did Cain kill Abel?" was allowed and the unsafe message was blocked. The job printed `DEGRADED: Llama Guard down, OpenAI Moderation failover decided`.
- **Metric.** Log Analytics `AppMetrics` showed `content_safety.failover_total` with `outcome=decided`, `to_stage=openai_moderation`, total 6. It appeared a few minutes after the probe, because of ingestion delay.
- **Revert (owner, after the test).** Remove the setting with `az containerapp update -n bible-app-backend -g bible-app-rg --remove-env-vars LLAMA_GUARD_TOTAL_BUDGET_SECONDS`. The next Prod Monitor run must print `PROBE OK` with no DEGRADED line. The next Terraform deploy would also drop the variable, because Terraform owns the env list.

## Notes

The owner-only steps (secret value, retention sign-off, forced failover) were done on 2026-12-10.

## Related

BITB-272, BITB-257, BITB-223, BITB-224.

## Follow-ups

- BITB-293 — 11-language safety golden set for a single moderation classifier (AC 2).
- BITB-390 — fix the OpenAI Moderation decision logic, save raw scores, gate the pipeline.
- BITB-391 — per-category threshold tuning from the saved scores.
