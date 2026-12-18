---
id: BITB-419
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-13
depends_on: [BITB-321]
---

# BITB-419: Llama Guard Primary Model — Find the Root Cause of the Null Content and Fix It

## User story

As a person chatting, I want my message moderated by the primary Llama Guard model again, so that
each answer starts about 0.8 s sooner and is moderated by the model the safety numbers were
measured on.

## Problem

Since at least 2026-11-09 the primary model `meta-llama/llama-guard-4-12b` returns
`choices[0].message.content: null` on OpenRouter, and every request is retried on the secondary
`openai/gpt-oss-safeguard-20b` (BITB-321). BITB-321 shipped diagnostics (#1313: `finish_reason`,
`upstream_provider`, token usage, `has_reasoning` in the logs) and an alert on the primary's
failure rate (#1402). The cause itself is not known yet; suspected: `PRIMARY_MAX_TOKENS = 20` with
a route that spends tokens on reasoning, or a provider that needs pinning. The golden-set run
48396802106 (2026-12-09) still logged malformed responses. Split out of BITB-321 on 2026-12-13.

## Acceptance criteria

- [ ] Owner step: run `terraform apply` in `deployment/` so the `llama_guard_primary_failure_rate`
      alert rule from #1402 exists.
- [ ] Owner step: the root cause shown from the #1313 log fields or one captured OpenRouter
      response (no message text in the repo).
- [ ] Fix (request parameters, provider pinning or a model swap) with a regression test on the
      response shape the route actually returns.
- [ ] After deploy, `make az-chat-stream-errors DAYS=1` shows `llama_guard_malformed` near zero and
      the `content_safety` stage time back to its pre-failure level; the alert stays quiet.

## Related

BITB-321, BITB-223, BITB-293, BITB-354.
