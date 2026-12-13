---
id: BITB-401
status: in-review
priority: P1
kind: fix
milestone: R2
size: M
created: 2026-12-10
prs: [1414, 1405, 1419]
follow_ups: [BITB-417]
depends_on: [BITB-178]
---

# BITB-401: Referent and Pushback Answers Still Fail the Live Golden Set (Luke 1:79 Class)

**Prompted by:** the owner's 2026-12-09 triage. The Luke 1:79 feedback (dated 2026-10-09) is the
original BITB-178 report, so it is not a new regression. But BITB-178's fix, which is on `main`,
does not hold in production: the live `interpretation` golden set keeps failing.

## Evidence: run 47837953308 (2026-12-07, `openrouter/meta-llama/llama-3.3-70b-instruct`)

- **40/81 passed (49%).** Earlier weekly runs ranged from about 43% to 79% (11-02 → 12-07).
- Luke 1:79 referent, one case per language: **7/11 failed** (it, es, fr, pt, ru, zh, ko). Most name
  John the Baptist, e.g. interp-002 (it) and interp-008 (ru).
- The 41 failures split about evenly:
  - **Wrong answer or caved:** the model names the wrong person, or accepts a wrong correction ("du hast
    absolut recht", de interp-072; pt interp-076, ru interp-078, hi
    interp-080; en interp-036 "Are you sure?" flips to John).
  - **Right person, no evidence:** the answer is right but never cites the deciding verse (1:78 for
    Luke, 8:35 for Acts 8:34), e.g. interp-030/031. That is exactly the user's complaint ("reading
    verse 78 is clear").
- These are real model failures, not checker false negatives: the answers were read directly.
- Checker note: the Hindi forbidden token `क्षमा` also means "forgiveness" ("पापों की क्षमा"), so it
  can fire on a correct answer. interp-080 fails for real anyway (it caves), but the token should be
  narrowed.

Code paths are in place (passage context 4 before/2 after, history carry-over, the
`INTERPRETATION_INTEGRITY_GUIDANCE` prompt rule). The passage block goes into the prompt only, so the
run JSON cannot show whether 1:78 reached the model; the first step proves that.

## Approach

1. Prove the context: a debug/probe mode (or a test through `chat()` with the real prompt builder)
   that shows the surrounding-passage block for Luke 1:79 in each language, with 1:78 present.
2. Strengthen where the rule sits: repeat the "re-read, name the deciding verse, don't cave"
   instruction next to the passage block / user turn, not only at the end of the system prompt.
   Consider detecting challenge turns ("are you sure", "bist du sicher", "sei sicuro", …, in all 11
   languages) and adding a per-turn instruction.
3. **Model comparison:** run the same 81 cases against one or two stronger candidate models, with
   the same prompts. If prompts alone cannot move Llama 3.3 70B, the result is a model decision for
   the owner, with numbers.
4. Narrow the Hindi `क्षमा` forbidden token.

**Moved from R1 to R2 (owner, 2026-12-13):** the fix (#1414) ships in 1.64.0, but the two owner
steps need three consecutive weekly live runs, and this is answer quality ("smoother chat"), not R1's
"safe and secure chat". R1 ships without waiting for them.

## Acceptance criteria

- [x] Test (11 languages) proving the Luke 1:79 prompt contains 1:78 in the user's translation (KJV vs WEB, Luther 1912)
- [ ] Owner step: Live `interpretation` pass rate ≥ 85% for 3 consecutive weekly runs, with **0** cases that accept a wrong correction (target proposed; owner to confirm, and it closes BITB-178's AC12)
- [ ] Owner step: Model comparison recorded with per-group numbers
- [x] Hindi forbidden-token false positive fixed in `api/golden_set/test_cases/interpretation.yaml`
- [x] The deciding-verse reminder sits inside the Surrounding Passage block, and a per-turn challenge note (11 languages, `chat/challenge.py`, flag `challenge_turn_guidance_enabled`) is appended to the final user message on challenge turns, prompt only

## Follow-ups

- BITB-417: measure recall and precision of the challenge-turn detector on real phrasing.
