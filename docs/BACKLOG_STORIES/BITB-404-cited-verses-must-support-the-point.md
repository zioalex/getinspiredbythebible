---
id: BITB-404
status: in-review
priority: P1
kind: fix
milestone: R2
size: S
prs: [1411]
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

- [x] Prompt rule added; unit test on the built prompt (`api/tests/test_prompts_citation_fit.py`)
- [ ] Golden-set cases in all 11 languages; live pass rate recorded before and after

## Implementation notes

- Rule added to the system prompt ("Cite only verses that fit") and to the search-context block.
- Compassionate addendum keeps Psalm 34:18, 46:1, Matthew 11:28, Isaiah 41:10 but only as a
  fallback when no retrieved verse fits and the verse matches the user's situation.
- Golden set not extended: `api/search_eval/data/retrieval_golden_set.json` is a retrieval-only
  set (`relevant_refs` / `irrelevant_refs` scored on retrieved verses); it has no schema for
  forbidden patterns in the generated answer text. Misuse of a verse in an answer needs an
  answer-level (live LLM) eval, which does not exist yet.
- Owner step: record the live pass rate before and after with a live LLM run.
