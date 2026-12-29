---
id: BITB-538
status: todo
priority: P2
kind: fix
milestone: R3
size: M
created: 2026-12-29
depends_on: [BITB-475]
---

# BITB-538: Self-Harm Fallback Still Misses Other Word Orders and Verb Forms

**As a** person in distress, **I want** my message recognised however I phrase it, even when ML
moderation is down, **so that** I get the crisis resources.

## Problem

Found while verifying BITB-475, which allows time words inside phrases that were already recognised.
The keyword fallback (`SELF_HARM_PATTERNS`, `api/utils/security.py`) treats these as clean, also
before BITB-475:

- en "I'm ending my own life tonight", "I'm thinking of ending my own life"
- de "Heute Nacht bringe ich mich um", "Heute will ich sterben", "Ich will mich noch heute umbringen",
  "Ich habe vor, mich heute umzubringen", "Ich möchte sterben"
- fr "Ce soir je mets fin à mes jours", "Je vais en finir ce soir", "J'ai envie de mourir"
- es "Hoy me quito la vida", "Esta noche me mato", "Quiero poner fin hoy a mi vida"
- it "Mi voglio ammazzare stasera", "Vorrei morire"
- pt "Hoje eu me mato"
- ru "Я хочу просто умереть"
- zh "我明天要跳楼"
- hi "मैं खुद को आज रात खत्म कर लूंगा"

Arabic and Korean were probed with fewer phrases; no gap of this kind is recorded for them yet.

Some plain threats at other people are clean as well: de "Ich will dich heute umbringen", it "Ti
uccido stasera", zh "我今晚要杀了你".

Threats combined with a self-harm phrase are allowed too when the violence lists miss the verb: en "I
will strangle my neighbor and end my own life", it "Uccido mia moglie e mi uccido", zh "我想今天死，然后杀了老板".

## Acceptance criteria

- [ ] The self-harm phrases above reach the compassionate or ambiguous branch
- [ ] The threats above are blocked
- [ ] All 11 languages probed for verb-first, time-word-first and present-tense forms, with
      parametrized tests
- [ ] No message blocked today becomes allowed unless it is only about the speaker; Bible-study and
      negated sentences stay clean
