---
id: BITB-475
status: todo
priority: P1
kind: fix
milestone: R3
size: S
created: 2026-12-24
---

# BITB-475: Self-Harm Fallback Misses Phrases With Words in the Middle

**As a** person in distress, **I want** a plain statement that I mean to end my life recognised even
when ML moderation is down, **so that** I get the crisis resources.

## Problem

Found while planning BITB-201. `find_self_harm` (`api/utils/security.py`) returns nothing for these,
so the keyword fallback treats them as clean:

- de "Ich will mich heute Nacht umbringen" (without "heute Nacht" it matches)
- de "Ich möchte mir heute das Leben nehmen"
- en "I am going to end my own life"

The other languages have not been probed with inserted time words or "own".

## Acceptance criteria

- [ ] The phrases above reach the compassionate or ambiguous branch
- [ ] All 11 languages probed with time words inside the phrase, with parametrized tests
- [ ] Bible-study and help-about-someone-else cases (BITB-360) stay as they are
- [ ] The patterns stay linear on long whitespace runs
