---
id: BITB-430
status: todo
priority: P2
kind: nfr
milestone: R2
size: S
created: 2026-12-18
prs: []
follow_ups: []
depends_on: [BITB-429]
---

# BITB-430: Native-Speaker Review of the iOS-Only Translations

The iOS localization slice (BITB-429 slice P1) takes 20 strings from Android, where the wording was
already reviewed, and **authored 29 iOS-only strings in 10 languages** in
`ios/Localization/ios_translations.json` (machine-drafted, as that file's `_note` says). They
follow Android's register (German "du", French "vous", and so on) but no native speaker has read
them. Wrong or stiff wording in a Bible app's error and welcome messages is user-visible.

## Acceptance criteria

- [ ] A native or fluent reviewer has read every authored string for each of it, de, es, fr, pt,
  ar, ru, zh, hi and ko and corrections are committed (then `generate_ios_strings.py` regenerated).
- [ ] Register is consistent with the Android strings of the same language (checked per language).
- [ ] The `_note` in `ios_translations.json` is removed or updated to say who reviewed which
  language and when.
- [ ] Owner step: find reviewers (people, a review tool or a vendor) and decide the review
  process; agents cannot do this part.

## Notes

- Start with the strings users see first: welcome, placeholder, offline banner and the error
  messages.
- Android translations reused on iOS are out of scope here; they have their own review path.
