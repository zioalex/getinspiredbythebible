---
id: BITB-526
status: done
priority: P2
kind: chore
size: S
created: 2026-12-28
prs: [1534]
follow_ups: [BITB-527]
depends_on: [BITB-496]
---

# BITB-526: Second free OpenCode fallback, and fail over on 404

## Problem

On 2026-12-28 `nvidia/nemotron-3-ultra-550b-a55b:free` answered 404 (`Function ... Not found for
account`, from NVIDIA through OpenRouter). It is the first fallback of the builtin agents and ten
of the twelve repository agents. 404 was not in the plugin's `retry_on_errors`, so the chain stopped there and
the paid hop was never tried.

## Fix

- Add 404 to `retry_on_errors`.
- Put `openrouter/z-ai/glm-5.3:free` between the NVIDIA model and the paid hop (owner's request), and raise
  `max_fallback_attempts` from 2 to 3 so that the paid hop stays reachable.
- The mechanical lanes (`i18n-qa`, `verse-parity-keeper`) keep their chain.

Why this model: it is the free variant of the model the main lanes already use, takes tool calls, has a 1M
context, is served by another provider than NVIDIA, and answered from the sandbox on 2026-12-23
(after 7 retries, BITB-466). Runner-up: `recursive/flint-v1.1:free`, released 2026-12-02, with lower
uptime on OpenRouter's page (92 to 98%). Figures come from web search copies of OpenRouter's pages, some
months old; the live catalogue was not reachable.

## Acceptance criteria

- [x] 2.6.7 with a local fake model and the generated config: GLM and the NVIDIA model return 404,
      `glm-5.3:free` answers.
- [x] Same, with `glm-5.3:free` failing too: the paid model is called.
- [x] Tests: the free hops have different vendors, the last hop is paid, and
      `max_fallback_attempts` equals the longest chain.
- [x] `agents.md` and the README describe the new chain.

## Follow-ups

- BITB-527: the weekly model probe does not cover the OpenCode models or notice a listed model
  that does not answer.
