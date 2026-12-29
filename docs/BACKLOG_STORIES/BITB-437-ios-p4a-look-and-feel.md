---
id: BITB-437
status: done
priority: P1
kind: feature
milestone: R2
size: L
created: 2026-12-18
prs: [1450, 1553]
follow_ups: [BITB-440, BITB-441]
depends_on: [BITB-429]
---

# BITB-437: iPhone Look and Feel Like Android, Welcome Chips, Quote Colouring, Splash (BITB-429 P4a)

Slice P4a of BITB-429. The iPhone app should look like the Android app: same palette, type and chat styling, with native iPhone controls kept.

## Requirements

- One shared theme in the app (colours, fonts, spacing) with Android's light and dark palettes (`Theme.kt`: parchment `#F8F5F0`, brown accent `#A35F38`, amber `#D97706` for verse links; dark copied exactly).
- Chat: serif welcome heading with the tan book icon, four random starter-question chips (tap sends), user and assistant bubbles in the Android colours, bordered pill input bar with a send arrow.
- Header like current Android: history, related verses with a count badge, Bible version, language, new chat.
- Verse references are amber underlined links; quoted text is serif italic on an amber tint, found by a hand-written scanner (no regex) for straight, curly, German, guillemet and CJK quote marks.
- History and Settings stay native grouped lists, restyled with the theme.
- Splash screen in Android's colours with the logo.
- All 11 languages, Arabic right-to-left, Dynamic Type, AA contrast. A test pins the palette hex values against `Theme.kt`.

## Acceptance criteria

- [x] Shared theme used by every screen; palette test against Android `Theme.kt` passes.
- [x] 100 starter prompts come from Android strings (all 11 languages); four random chips on the welcome screen; tapping one sends it.
- [x] Quote scanner tested across the 11 languages' quote styles; no regex (guard green).
- [x] Header matches Android (history, related verses with count badge shown only when there are related verses, Bible version, language, new chat); badge shows the related-verses count. Android's book icon is the Bible-version picker, which the iPhone header has too (it opens a sheet with the same choices as Settings).
- [x] Splash configured; macOS CI green. (Splash done: launch colour and logo in Android's splash colours.)
- [x] Owner step: install the build and compare side by side with Android (light and dark). (owner confirmed 2026-12-29)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).

## Known exceptions

- Amber verse links on a white bubble are about 3.2:1 contrast. This matches Android (`tertiary` `#D97706` on white) and is kept for parity on purpose, not an oversight.
- Android Korean `prompt_suggestion_27` and `prompt_suggestion_90` are identical text. Android is unchanged; the iPhone chip chooser never shows two equal prompts.
