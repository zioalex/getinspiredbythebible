---
id: BITB-433
status: done
priority: P1
kind: fix
milestone: R3
size: S
created: 2026-12-18
prs: [1451]
follow_ups: [BITB-443]
depends_on: []
---

# BITB-433: Crisis Card Fallback When the Payload Is Missing or Unparseable

Found by the BITB-429 slice P2 verification. All clients send `supports_crisis_card: true`, so on a
crisis turn the server skips its markdown helpline text and relies on the card. If the
`crisis_resources` event cannot be read, the person gets no helpline at all.

## Problems

- Android: `EventSourceParser.kt` logs a `crisis_resources` event it cannot decode (or whose
  `resources` is null) and emits nothing, so no card shows. `CrisisResourcesDto.internationalUrl`
  also defaults to a fixed address instead of coming from the server.
- Web: checked `frontend/src/app/[locale]/ChatIsland.tsx` (`if (chunk.resources)`): a
  `crisis_resources` chunk without `resources` renders no card. A body that is not valid JSON is
  dropped by the stream reader before this check. Same gap as Android.
- iOS (BITB-429 P2) already turns a missing or malformed payload into an empty card that shows the
  heading, the "call your local emergency number (112 works from most mobile phones)" hint and the
  answer text. This is the reference behaviour.

## Acceptance criteria

- [x] Android: a `crisis_resources` event with a missing, null or undecodable `resources` shows the
  crisis card with the 112 fallback hint (`crisis_local_emergency_hint`) and the answer text; unit
  test for `EventSourceParser` and a Compose test for the empty card.
- [x] Web: the same, in `ChatIsland.tsx`; a vitest case for a chunk with no `resources` and one with
  an empty object.
- [x] A card with no usable international link hides that link instead of using a built-in address,
  on Android and web (as on iOS).
- [x] Parity registry: the `crisis-resources-card` iOS note no longer says "safer than Android".

## Follow-ups

- BITB-443: Android decodes the whole crisis payload at once, and line `url`s are not validated as http/https.
