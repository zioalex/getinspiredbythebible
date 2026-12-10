---
id: BITB-404
status: todo
priority: P1
kind: fix
size: S
created: 2026-12-10
depends_on: []
---

# BITB-404: Cited Verses Must Support the Point They Illustrate

**Prompted by:** the "Help me find meaning in my suffering" feedback (rated unhelpful). The answer
used Psalm 142:6 ("Deliver me from my persecutors") to illustrate "suffering can help others", and
Psalm 40:17 for "trust God's timing".

## Root cause

- The context block calls retrieved verses "verified" and says "use these to support your response
  when relevant" (`api/chat/prompts.py`, search context builder). Nothing says to skip a verse whose
  plain meaning does not support the claim.
- The compassionate addendum names fixed verses (Psalm 34:18, Psalm 46:1, Matthew 11:28, Isaiah 41:10;
  `api/chat/prompts.py:842`, `:860`). The paraphrased 34:18 in this answer came from there, not from
  retrieval.

## Approach

1. Add a rule: cite only verses whose plain meaning supports the sentence they are attached to; it
   is fine to cite fewer verses.
2. Decide whether the addendum's fixed verse list stays (as a fallback when retrieval is weak) or
   goes.
3. Add golden-set cases (all 11 languages) for "meaning in suffering"-type questions, with
   forbidden misuse patterns.

## Acceptance criteria

- [ ] Prompt rule added; unit test on the built prompt
- [ ] Golden-set cases in all 11 languages; live pass rate recorded before and after
