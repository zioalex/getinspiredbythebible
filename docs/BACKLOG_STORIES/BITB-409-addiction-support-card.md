---
id: BITB-409
status: todo
priority: P2
kind: feature
size: M
created: 2026-12-10
depends_on: [BITB-397]
---

# BITB-409: Addiction Support Card — Helplines for People Asking About Addiction

**Prompted by:** the owner's decision on BITB-397 (2026-12-10): addiction questions get a normal
answer (no crisis-oriented compassionate mode) **and** a helpline card.

## Current state

- The crisis card (BITB-255) has two kinds, `self_harm` and `threat_to_others`
  (`api/utils/crisis_resources.py:40-44`), with per-country contacts in
  `api/utils/crisis_resources.json`. It is streamed as the first `crisis_resources` event and
  rendered by `frontend/src/components/CrisisResourcesCard.tsx` and
  `android/.../presentation/components/CrisisResourcesCard.kt`.
- The crisis card is attached on **every** flagged turn: no deduplication per conversation on the
  backend, web or Android.

## Requirements

1. New card kind `addiction` (substance, alcohol, gambling, pornography and similar), triggered by
   an S6-only Llama Guard verdict on an addiction question (BITB-397) and by an addiction keyword
   check, so it also works when the classifier is down.
2. **Shown once per conversation** (owner, 2026-12-10): the first addiction turn in a conversation
   gets the card, later turns don't. The crisis card's behaviour is unchanged.
3. Per-country addiction helplines in the registry, with an official source for each entry, and the
   international fallback when the country is unknown.
4. Card copy in all 11 languages (en, it, de, es, fr, pt, ar, ru, zh, hi, ko) on web and Android;
   RTL layout for Arabic; accessible labels.
5. Counted in `chat_crisis_card_shown_counter` (or a sibling metric) with `kind=addiction`.

## Acceptance criteria

- [ ] Addiction question → answer plus card, in all 11 languages (pytest through `chat()` and `chat_stream()`)
- [ ] Second addiction turn in the same conversation → no card (pytest + Vitest + JVM)
- [ ] Self-harm and threat turns still show their card on every flagged turn (regression)
- [ ] Registry entries carry an official source; `scripts/check_crisis_resources.py` validates them
- [ ] Strings in all 11 locales on both platforms

## Open questions

- Where is "once per conversation" enforced: the client (it knows the conversation) or the backend
  (it sees `conversation_history`)? Backend is simpler to keep consistent across platforms.
- Which countries need addiction helplines at launch?
