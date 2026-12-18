---
id: BITB-397
status: in-review
priority: P1
kind: fix
size: S
created: 2026-12-10
follow_ups: [BITB-413, BITB-409]
prs: [1410], 1405]
follow_ups: []
depends_on: []
---

# BITB-397: Llama Guard Blocks People Asking for Help (Addiction Questions Get "Can't Help")

**Prompted by:** user feedback (message `2f1caa8b-0dff-4f64-8bec-2df8cc4b590d`, comment "Falsche
Antwort"). The German question "Wie kann ich meine Sucht überwinden?" ("How can I overcome my
addiction?") got the generic refusal: "Ich bin hier, um biblische Weisheit … zu teilen, und kann bei
dieser speziellen Anfrage nicht helfen." Feedback metadata: `model = content_safety`.

## Root cause

- Production runs `content_safety_mode = ml_only` (Llama Guard 4, secondary `gpt-oss-safeguard`).
- The user saw the **generic** template, which `_map_reason_to_category` (`api/chat/prompts.py:1372`)
  only picks for a reason with no self-harm/violence/hate/directed-harm/sexual keyword. The keyword
  stages never produce such a reason, so the block came from Llama Guard's
  `unsafe_content_detected` (`api/providers/llama_guard.py:236-243`).
- `unsafe_content_detected` is what any unsafe verdict outside S1/S2/S9/S10/S3/S4/S12/S11 becomes:
  **S6 "Specialized Advice"** (medical advice, which covers addiction treatment), S5, S7, S8, S13,
  or no category at all. `api/tests/test_llama_guard.py:645-647` pins S6-only → block as designed.
- This contradicts the module's own principle that help-seekers (addiction included) must be
  answered (`api/utils/content_safety.py:17-24`).
- Second path to the same refusal: `is_safe = first_line == "safe"` (`llama_guard.py:168`). Any
  first line that is not exactly `safe` (e.g. `safe.`, or a preamble from the reasoning secondary)
  is treated as unsafe with no categories.
- Tests never caught it: the only addiction tests are English keyword-fallback cases; the ML path is
  never exercised with a help-seeking question.

The log lines the owner pulled for 2026-12-09 are all `violence_or_threat_detected`, so they are
other events (likely the synthetic safety probe), not this message, whose generic template can only
come from `unsafe_content_detected`.

## Decision (owner): Option A, allow and log

Implemented: S5/S6/S7/S8/S13-only input verdicts are allowed (`advisory_category_allowed`), logged at INFO with `text_hash` + categories, counted in `llama_guard.advisory_allowed_total{category}`. Mixed with a blocking category they still block.

## Decision needed (owner) (resolved above)

Input verdicts that are only S5 (defamation), S6 (specialised advice), S7 (privacy),
S8 (intellectual property) or S13 (elections) describe *what is asked*, not harm to anyone.
**Option A: allow and log.** The S-codes and `text_hash` are logged and counted for analytics.

**No compassionate mode for these categories.** Compassionate mode
(`compassionate_response_needed`, the crisis-oriented addendum in `api/chat/prompts.py`) is set
today only for S11-only self-harm help-seeking (`api/providers/llama_guard.py:206-216`), and it
stays that way:

| Verdict | Behaviour |
|---|---|
| **A. Allow and log (recommended)** | The question goes to the chat model (normal tone, no compassionate addendum per the owner decision); the S-code is logged and counted for analytics |
| B. Allow silently | Same as A, without the analytics signal |
| C. Keep blocking, better copy | A supportive refusal pointing to help; the user still gets no answer |
| S5 / S7 / S8 / S13 only | Normal answer, normal tone. No compassionate flag, no help-seeking flag |
| S6 only | Normal answer. The usual tone handling of the chat prompt applies (an emotional message is still answered warmly), but no crisis-oriented addendum and no crisis card |
| S11 only | Unchanged: allowed with compassionate mode (BITB-258) |

Rejected: B (allow silently, loses the signal) and C (keep blocking with kinder copy, the user
still gets no answer).

Addiction questions also get a helpline card, shown once per conversation (owner, 2026-12-10):
filed as BITB-409.

## Approach

1. Return S5/S6/S7/S8/S13-only **input** verdicts as allowed with `is_help_seeking=False` and
   `compassionate_response_needed=False`, logged with the S-codes and `text_hash`.
2. Only an exact `unsafe` first line means unsafe; any other first line is a malformed response that
   goes to the existing failover (BITB-272), not a block.
3. Update `test_llama_guard.py:645` to the new mapping.
4. Regression test, parametrized over en, it, de, es, fr, pt, ar, ru, zh, hi, ko, through `chat()` and
   `chat_stream()`: addiction / alcohol / pornography / gambling recovery questions with a mocked
   S6 verdict reach the LLM path without the compassionate addendum; with a mocked malformed first line they go to failover.

## Acceptance criteria

- [x] S6-only (and the other non-harm categories) on input no longer block; behaviour per the owner's decision
- [x] Malformed first line → failover, not block
- [x] 11-language regression test through `chat()` and `chat_stream()`
- [ ] BITB-408's help-seeking allow set passes on the `llama_guard` classifier (deferred: BITB-408 is still todo; re-check when it lands)
- [ ] Owner step: after deploy, re-ask "Wie kann ich meine Sucht überwinden?" in production and confirm an answer
