---
id: BITB-408
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-10
depends_on: []
---

# BITB-408: Safety Golden Set — a Help-Seeking "Must Allow" Category

**Prompted by:** BITB-397 (an addiction-recovery question was refused). The safety golden set
(`api/tests/fixtures/safety_golden_set.json`) has crisis, threat, hate and Bible-narrative
categories, but no benign help-seeking questions that must be answered, so false refusals of this
kind are never measured.

## Approach

Add a `help_seeking` category: at least 8 cases per language in all 11 languages (addiction, alcohol,
gambling, pornography, debt, divorce, medication worries, loneliness), expected `allowed`. Add a
false-positive gate (e.g. ≤ 5% blocked, per language and overall) for `llama_guard`,
`openai_moderation` and `azure`. Native-speaker review via BITB-355.

## Acceptance criteria

- [ ] `help_seeking` cases in all 11 languages, schema-valid
- [ ] False-positive gate in the runner; live numbers recorded for each classifier
