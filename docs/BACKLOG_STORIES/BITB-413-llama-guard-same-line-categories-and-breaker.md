---
id: BITB-413
status: todo
priority: P2
kind: nfr
size: XS
created: 2026-12-11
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

## Acceptance criteria

- [ ] Same-line `unsafe S1` blocks (or the decision to fail over is recorded) with a test
- [ ] Case/punctuation normalisation of codes decided and tested
- [ ] Breaker behaviour on malformed verdicts documented
