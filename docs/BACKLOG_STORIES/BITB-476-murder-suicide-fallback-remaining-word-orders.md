---
id: BITB-476
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-24
---

# BITB-476: Murder-Suicide Fallback — Remaining Word Orders

Follow-up to BITB-201. Still not recognised as naming a third party:

- words between the act and the target: "kill myself with a gun and my family tonight"
- a following clause that starts with "when", "if", "after" or "but" (left out on purpose, because
  those mostly start an unrelated clause): "kill myself and my family when they sleep"
- nouns and places outside the listed words
- "I want to die, my wife and kids too" (`die` is not one of the English acts)

The word lists have no native-speaker review.

## Acceptance criteria

- [ ] Each case above is either matched (all 11 languages) or recorded as accepted
- [ ] The benign cases added by BITB-201 stay compassionate-only
