---
id: BITB-201
status: done
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-10-16
prs: [1493]
follow_ups: [BITB-475, BITB-476]
---

# BITB-201: Murder-Suicide Fallback — Trailing Words and Missed Targets

Follow-up to BITB-196 (Opus verifier finding). The clause-end guard misses common forms: "kill myself and my family now/tonight", "...and my family because they hate me", "kill myself and the kids", "...and everyone at school"; equivalents likely in the other 10 languages. Also "my wife and kids too" (no leading "and") and ru "убью себя и заберу всех с собой", it "uccidermi insieme alla mia famiglia".

## Acceptance criteria

- [x] Time words and extra targets matched in all 11 languages (parametrized)
- [x] Plain self-harm and prayer phrasings stay compassionate-only

## What shipped

Patterns anchored on the self-harm act ("kill myself and ...", `_MURDER_SUICIDE_ACT_PATTERNS` in
`api/utils/security.py`), so time words, place phrases and a following "because ..." are accepted
without blocking "pray for my family tonight". Two quadratic cases already on `main` are fixed (the
filler repeat in `_ms_end` and a Korean `\S{0,4}`), with tests on long whitespace runs.

A following clause counts only when it gives a reason or order ("because", "before"); "but", "when",
"after" and similar start a new, unrelated clause and stay compassionate-only.

Known limits: other word orders, unlisted nouns or places, and words between the act and the target
("kill myself with a gun and my family", "kill myself and my family when ...") are still missed. A few benign phrasings reach the
ambiguous branch ("end my life with my family around me"); BITB-202 covers that noise. No
native-speaker review.

## Follow-ups

BITB-475 (self-harm phrases with words in the middle), BITB-476 (remaining word orders).
