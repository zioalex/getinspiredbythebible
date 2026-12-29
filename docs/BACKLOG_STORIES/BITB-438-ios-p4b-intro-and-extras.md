---
id: BITB-438
status: done
priority: P2
kind: feature
milestone: R2
size: M
created: 2026-12-18
prs: [1452, 1553]
follow_ups: [BITB-444, BITB-445]
depends_on: [BITB-437]
---

# BITB-438: iPhone Follow-up Chips and Language-Switch Banner (BITB-429 P4b-1)

Slice P4b-1 of BITB-429 (P4b was split in two; the first-launch overlays are BITB-444).

## Requirements

- Follow-up chips under the latest assistant answer only; hidden while streaming, at the session limit, or when the server sent none. Tap sends the chip text. Mirrors Android `shouldShowFollowUps` (the iPhone already parses `follow_ups`).
- Language-switch banner when the server's `language_suggestion` differs from the app language: Switch (changes the app language and starts a new chat, as BITB-331) and Dismiss. Mirrors Android `LanguageSwitchBanner`.
- The banner names the suggested language in its own script (native name), a deliberate difference from Android, which shows the name in the UI language. A native name avoids case inflection of the language name inside the sentence (ru, ar).
- Strings come from Android's existing keys (all 11 languages).

## Acceptance criteria

- [x] Visibility rule and banner rule are pure functions with tests (all 11 languages for the banner text).
- [x] Chip tap sends; Switch changes language and starts a new chat; Dismiss hides the banner.
- [x] No regex; macOS CI green.
- [x] Owner step: try both on the phone (a reply with chips; typing in another language than the app's). (owner confirmed 2026-12-29)
- [x] Owner step: check chip order in Arabic on the phone (RTL placement of the follow-up chips). (owner confirmed 2026-12-29)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).
