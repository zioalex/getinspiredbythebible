---
id: BITB-413
status: done
priority: P2
kind: nfr
milestone: R3
size: XS
created: 2026-12-11
prs: [1492]
follow_ups: [BITB-474]
depends_on: []
---

# BITB-413: Llama Guard Parser Edge Cases After the BITB-397 Strict Verdict Line

Follow-up of BITB-397 (verifier findings, 2026-12-11).

- `unsafe S1` / `unsafe: S1` on one line used to block; since BITB-397 any first line other than
  exactly `safe`/`unsafe` is malformed and goes to failover (OpenAI moderation decides). Decide
  whether to accept `unsafe` followed by codes on the same line (safer) and pin it with a test.
- Lowercase or punctuated codes (`s6`, `S6.`) and unknown codes (`S14`) still block as
  `unsafe_content_detected`; consider normalising them.
- Malformed verdicts from both models now count as circuit-breaker failures in `analyze_text`; a
  model that keeps answering in a bad format opens the breaker. Document or tune it.

## Decisions (2026-12-24)

- **Same line:** `unsafe S1,S9` (also `unsafe: S1`, `unsafe - s1 s9.`) is accepted and mapped
  like the two-line form, so it blocks or allows without a second call. Before this change it was
  malformed: the secondary model was asked first, then OpenAI Moderation. `unsafe` followed by
  anything but codes on that line stays malformed, and so does extra text on later lines of a
  single-line verdict.
- **Codes:** case-insensitive, `S06` reads as `S6`, de-duplicated. Only whitespace, commas,
  semicolons and single dots may surround them: `S8-S13` or `S8..S13` could be a range that
  covers blocking codes, so it blocks.
  `unsafe\ns11` is now the same compassionate allow as `unsafe\nS11`, and `s6.` is advisory.
  Unknown codes (`S14`) are kept and block.
- **Other text in two-line category lines** adds `UNPARSED` (never advisory, so it blocks); the
  model's words are not stored.
- **Breaker:** kept as is. A request where both models return a malformed verdict is one failure;
  a secondary recovery resets the count. Documented in `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md`
  and tuned with the `llama_guard_breaker_*` settings.
- **Out of scope:** `safe` followed by more lines (`safe\nS1`) is still safe, as before.

## Acceptance criteria

- [x] Same-line `unsafe S1` blocks (or the decision to fail over is recorded) with a test
- [x] Case/punctuation normalisation of codes decided and tested
- [x] Breaker behaviour on malformed verdicts documented

## Follow-ups

- BITB-474: a non-JSON 200 from Llama Guard fails the whole chat request instead of failing over.
