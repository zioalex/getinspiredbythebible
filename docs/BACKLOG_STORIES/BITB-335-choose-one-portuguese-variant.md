---
id: BITB-335
status: done
priority: P3
kind: fix
size: M
created: 2026-11-16
follow_ups: [BITB-383, BITB-384]
prs: [1312]
---

# BITB-335: Choose One Portuguese Variant Across Web and Android

**Follow-up of:** BITB-331 / BITB-334 (verifier findings, 2026-11-16).

## Problem

Web `frontend/messages/pt.json` is mostly European Portuguese ("Partilhe", "estou a") with a few Brazilian forms; Android `values-pt` is Brazilian ("Compartilhe"). The owner must pick one variant (or split pt-PT / pt-BR) before the strings are harmonised.

## Decision

Owner decision (2026-12-03): the app's Portuguese is **European Portuguese (pt-PT)**.

## Acceptance criteria

- [x] Owner step: decide pt-PT, pt-BR or a split. Decided: pt-PT (owner, 2026-12-03).
- [x] Both platforms use the chosen variant consistently; key parity holds (`frontend/messages/pt.json`, `android/app/src/main/res/values-pt/strings.xml`).
- [x] Regression tests fail if Brazilian-only forms reappear (`frontend/src/test/pt-european.test.ts`, `WelcomeTranslationsTest`).

## Out of scope (follow-up)

- The text-to-speech voice locale is still pt-BR (`frontend/src/lib/speech.ts`, Android `SpeechEngine.kt`); switching it to pt-PT is a separate change.
- Filed as BITB-383 (pt-PT read-aloud voice) and BITB-384 (Android `many` plural bug found during verification).
