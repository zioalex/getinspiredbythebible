---
id: BITB-383
status: todo
priority: P3
kind: fix
size: S
created: 2026-12-03
depends_on: [BITB-335]
---

# BITB-383: Read Aloud Should Use a European Portuguese Voice

**Follow-up of:** BITB-335 (owner chose pt-PT, 2026-12-03).

## Problem

The UI text is now European Portuguese, but read-aloud still requests a Brazilian voice: `frontend/src/lib/speech.ts` maps `pt` to `pt-br` and `android/.../tts/SpeechEngine.kt` maps `pt` to `pt-BR`. A pt-PT reader hears a Brazilian voice. Fall back to pt-BR only when no pt-PT voice is installed, on both platforms, with the cross-platform speakable-text parity tests updated.

## Acceptance criteria

- [ ] Web and Android prefer a `pt-PT` voice and fall back to any `pt` voice.
- [ ] Parity tests (`speech.test.ts`, `SpeakableTextParityTest.kt`) updated.
