---
id: BITB-321
status: done
priority: P1
kind: fix
milestone: R1
size: S
created: 2026-11-15
prs: [1313, 1402, 1415]
follow_ups: [BITB-419]
---

# BITB-321: Llama Guard Primary Model Returns Null Content on Every Call

## Problem

Since at least 2026-11-09 (the start of the 7-day log window), **every** call to the primary
content-safety model `meta-llama/llama-guard-4-12b` (`api/providers/llama_guard.py`, `MODEL`)
fails with `Llama Guard API returned malformed response shape`. OpenRouter answers with
`choices[0].message.content: null`. Every chat message then retries on the secondary
`openai/gpt-oss-safeguard-20b` (reasoning model, `SECONDARY_MAX_TOKENS = 800`).

Evidence: `make az-chat-stream-errors DAYS=7` (2026-11-16) shows `llama_guard_malformed` ==
`llama_guard_primary_failed` in every hour across revisions 0000064–0000078.

## Impact

- About +0.8 s on every chat turn (`content_safety=780–850ms` in `chat_stage_timings`).
- Moderation runs entirely on the secondary model. Its precision and recall in the 11
  languages are less validated than the primary's (see BITB-293's golden set).
- The breaker never opens (the secondary recovers), so nothing alerts.

## Suspected cause

The primary call uses `PRIMARY_MAX_TOKENS = 20` and no `reasoning` field. If the route
OpenRouter now picks for this model spends tokens on reasoning, or needs a provider
preference, the visible content can be empty. Reproduce with a direct OpenRouter call (needs the
key) and compare `usage`, `finish_reason` and `provider`.

## Acceptance criteria

- [ ] (moved to BITB-419) Owner step: root cause shown with a captured OpenRouter response (no message text in the repo).
- [ ] (moved to BITB-419) Fix (request parameters, provider pinning or a model swap) with a regression test on the
      response shape the route actually returns.
- [x] A metric or alert fires when the primary failure rate is above X% for an hour, so a
      silently dead primary is caught. (#1402; Owner step: `terraform apply` creates the rule)
- [ ] (moved to BITB-419) Owner step: run `terraform apply` in deployment/ so the alert rule exists.
- [ ] (moved to BITB-419) Owner step: after deploy, `make az-chat-stream-errors DAYS=1` shows `llama_guard_malformed`
      near zero and `content_safety` stage time back to its pre-failure level.

**Closed 2026-12-13 (owner decision):** the diagnostics (#1313) and the primary-failure alert
(#1402) shipped. The root cause, the fix and the owner steps above moved to BITB-419 (R2): the
secondary model recovers every request and the OpenAI Moderation failover passed its golden-set
gate (BITB-288), so the dead primary costs latency, not safety, in R1.

## Progress (2026-11-17)

Shipped diagnostics + tolerant parsing: malformed-response logs now carry `finish_reason`,
`upstream_provider`, token usage and `has_reasoning`/`has_refusal` (never message text), and
list-of-parts `content` is joined instead of rejected. Root cause still needs a live capture
(no OpenRouter key in the automation sandbox) — read the new log fields after deploy.
The failure-rate alert and the fix itself remain open acceptance criteria.

## Progress (2026-12-10)

Added `llama_guard_primary_failure_rate` (deployment/monitoring.tf): Sev3, PT1H window and
cadence, fires when the failed share of `llama_guard.primary_result_total` exceeds
`llama_guard_primary_failure_alert_threshold` (default 0.5) with at least 10 attempts. This
reverses BITB-223's "redundant" removal: the secondary recovers every request, so neither the
fallback burn rules nor the probe could see a dead primary. Contract pinned by
`api/tests/test_monitoring_llama_guard_primary_alert.py`. The root-cause fix still needs the
owner's live capture, so the story stays in progress.
