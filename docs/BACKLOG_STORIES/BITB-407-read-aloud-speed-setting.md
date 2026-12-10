---
id: BITB-407
status: todo
priority: P3
kind: feature
size: M
created: 2026-12-10
depends_on: []
---

# BITB-407: Read Aloud — Reading Speed Setting (Web + Android)

**Prompted by:** user feedback "Great app, please add audio speed controls." (confirmed a real
request by the owner, 2026-12-09). Speed was out of scope in BITB-119 and BITB-205.

## Current state

- Web: `frontend/src/lib/speech.ts` speaks each chunk with its own utterance and sets only `voice`
  and `lang`, never `rate`. The only stored TTS setting is "Show Listen button"
  (`frontend/src/lib/ttsPreference.ts`).
- Android: `tts/SpeechEngine.kt` never calls `setSpeechRate`. The only stored TTS setting is
  `show_listen_button` (`data/preferences/TtsPreferences.kt`).
- Both engines already restart from the current chunk on resume, so a speed change mid-reading can
  reuse that path.

## Approach

- Web: store `voxquieta.speechRate` (same pattern as `ttsPreference.ts`), set `utterance.rate`, add a
  menu row next to "Show Listen button" with 0.75×, 1×, 1.25×, 1.5×. Mid-reading change: `cancel()`
  then restart the current chunk.
- Android: DataStore float preference, `tts.setSpeechRate()` before queueing, restart at the current
  chunk on change, settings row in the TTS section.
- Cap at 1.5×: some CJK and Hindi voices distort above it.

## 11 languages and accessibility

2–3 new strings in all 11 `frontend/messages/*.json` and `android/app/src/main/res/values*/strings.xml`;
locale-aware "1.25×" formatting (ar, hi). Radio-group semantics, keyboard operable, 44px targets,
RTL-safe layout; TalkBack labels and `Role.RadioButton` on Android.

## Acceptance criteria

- [ ] Web: preference round-trip, `utterance.rate` set, mid-reading change restarts the current chunk (Vitest)
- [ ] Android: `setSpeechRate` before speak, default 1.0, mid-reading restart (JVM); settings row (Compose)
- [ ] Strings in all 11 languages on both platforms

## Open questions

- Settings only, or also a quick control beside the Listen button?
- Range: 0.75×–1.5× in 0.25× steps, or also 0.5× and 2×?
- Record the speed in `tts_started` telemetry?
