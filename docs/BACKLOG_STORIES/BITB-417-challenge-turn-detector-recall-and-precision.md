---
id: BITB-417
status: todo
priority: P2
kind: fix
size: S
created: 2026-12-13
depends_on: [BITB-401]
---

# BITB-417: Challenge-Turn Detector — Measure Recall and Precision on Real Pushback Phrasing

**Prompted by:** the BITB-401 verification. `api/chat/challenge.py` detects "are you sure?"-style turns with
hand-written regexes in 11 languages. They were tuned on the 34 golden pushback cases plus about 100
adversarial strings, so they are a heuristic, not a measured classifier.

## Known gaps (checked against the code on 2026-12-13)

- Some colloquial or typo-ridden phrasings still miss, so the per-turn "re-read the passage, name the
  deciding verse" note is not added and the answer relies on the system-prompt rule alone.
- Two phrasings are kept despite being ambiguous because golden cases need them: `Stimmt das?` and
  `Isn't she/he …`. A first-turn-after-history question using them gets the note wrongly.
- A false positive tells the model the user is questioning its last answer, which can make it defend
  that answer instead of answering the new question.

## Approach

1. Sample real second-turn messages from production feedback/logs (privacy-safe: only the matched
   flag and language, never the text) to count how often the note fires.
2. Review a sample per language with a native speaker; adjust patterns; add the cases to
   `api/tests/test_challenge_turn.py`.
3. Decide whether a cheap model-based classifier is worth it over regexes.

## Acceptance criteria

- [ ] Fire rate per language measured from production, without storing message text
- [ ] Native-speaker review of misses and false positives in at least 4 languages
- [ ] Patterns and tests updated; parity across all 11 languages
- [ ] Owner step: decide regex vs classifier once the numbers exist
