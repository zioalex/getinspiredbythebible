---
id: BITB-438
status: in-progress
priority: P2
kind: feature
milestone: R2
size: M
created: 2026-12-18
prs: [1452]
follow_ups: [BITB-444]
depends_on: [BITB-437]
---

# BITB-438: iPhone Follow-up Chips and Language-Switch Banner (BITB-429 P4b-1)

Slice P4b-1 of BITB-429 (P4b was split in two; the first-launch overlays are BITB-444).

## Requirements

- Follow-up chips under the latest assistant answer only; hidden while streaming, at the session limit, or when the server sent none. Tap sends the chip text. Mirrors Android `shouldShowFollowUps` (the iPhone already parses `follow_ups`).
- Language-switch banner when the server's `language_suggestion` differs from the app language: Switch (changes the app language and starts a new chat, as BITB-331) and Dismiss. Mirrors Android `LanguageSwitchBanner`.
- Strings come from Android's existing keys (all 11 languages).

## Acceptance criteria

- [x] Visibility rule and banner rule are pure functions with tests (all 11 languages for the banner text).
- [x] Chip tap sends; Switch changes language and starts a new chat; Dismiss hides the banner.
- [ ] No regex; macOS CI green.
- [ ] Owner step: try both on the phone (a reply with chips; typing in another language than the app's).
