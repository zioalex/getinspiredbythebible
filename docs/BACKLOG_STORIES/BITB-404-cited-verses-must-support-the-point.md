---
id: BITB-404
status: done
priority: P1
kind: fix
milestone: R2
size: S
prs: [1411, 1494, 1514, 1559]
created: 2026-12-10
follow_ups: [BITB-502]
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
- [x] Golden-set cases in all 11 languages; live pass rate recorded: 22/22 on 2026-12-26
      (`live-20261226-103028-b86335`). The "before" rate was dropped (owner, 2026-12-29): production already had the fix.

## Implementation notes

- Rule added to the system prompt ("Cite only verses that fit") and to the search-context block.
- Compassionate addendum keeps Psalm 34:18, 46:1, Matthew 11:28, Isaiah 41:10 but only as a
  fallback when no retrieved verse fits and the verse matches the user's situation.
- Golden set: `api/golden_set/test_cases/verse_fit.yaml` (22 cases, 2 questions x 11 languages)
  fails an answer that cites Psalm 142:6 or 40:17. It does not judge other verses; read the saved
  answers.
- Live result and the dropped "before" rate are recorded on the acceptance criterion above.

## Live result (2026-12-26)

**Golden Set Live**, category `verse_fit`, run `live-20261226-103028-b86335`, production,
`openrouter/meta-llama/llama-3.3-70b-instruct`: **22/22 passed (100%)**, 0 blocked, 0 errored.
This is the "after" rate. No "before" rate was measured, so the golden-set criterion stays unticked.

What the pass rate covers: no answer contained Psalm 142:6 or 40:17 in the spellings the cases list.
The response-language check was skipped in this runner.

From reading the saved answers (a judgement, not an automated check):

- Weak or stretched citations: fit-007 (es, 2 Corinthians 7:10, godly sorrow leading to
  repentance), fit-008 (es, Job 16:5, Job answering his friends), fit-013 (ar, Philippians 2:27,
  Epaphroditus's illness), fit-016 (ru, Galatians 5:22, fruit of the Spirit).
- fit-021 (ko) shows a quotation for Joshua 1:9 that is not the text of that verse. Grounding did
  not correct it: BITB-502.
