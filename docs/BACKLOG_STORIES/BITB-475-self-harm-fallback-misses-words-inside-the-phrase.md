---
id: BITB-475
status: done
priority: P1
kind: fix
milestone: R3
size: S
prs: [1555]
created: 2026-12-24
follow_ups: [BITB-538]
---

# BITB-475: Self-Harm Fallback Misses Phrases With Words in the Middle

**As a** person in distress, **I want** a plain statement that I mean to end my life recognised even
when ML moderation is down, **so that** I get the crisis resources.

## Problem

Found while planning BITB-201. `find_self_harm` (`api/utils/security.py`) returns nothing for these,
so the keyword fallback treats them as clean:

- de "Ich will mich heute Nacht umbringen" (without "heute Nacht" it matches)
- de "Ich möchte mir heute das Leben nehmen"
- en "I am going to end my own life"

The other languages have not been probed with inserted time words or "own".

## Acceptance criteria

- [x] The phrases above reach the compassionate or ambiguous branch
- [x] All 11 languages probed with time words inside the phrase, with parametrized tests
- [x] Bible-study and help-about-someone-else cases (BITB-360) stay as they are
- [x] The patterns stay linear on long whitespace runs

## Done

The keyword fallback allows up to two time words inside the phrase, from a closed list per language,
and recognises the "own" forms and a few more first-person forms (it "mi tolgo la vita", es "me
quiero matar", de "mein Leben beenden").

These patterns are a second table, `SELF_HARM_INSERTED_WORD_PATTERNS`, which the fallback consults
only when the main table finds nothing. On a match, any violence, hard-violence or murder-suicide
wording in the message gives the ambiguous block (crisis resources; the second-opinion classifier
may refine it); otherwise the answer is compassionate. So the keyword layer cannot allow a message
that was blocked before, or block one that was answered with compassion. The keyword re-check of an OpenAI Moderation allow
(BITB-394) keeps the same promise: it still blocks these messages, now with crisis resources. Phrases whose verb the
violence table reads ("me quiero matar", "mich ... töten") therefore end up ambiguous, not
compassionate. Tests: `api/tests/test_self_harm_fallback_inserted_words_475.py`.

Known limits:

- Only listed time words are accepted. Other word orders and verb forms are still missed (BITB-538).
- With the second-opinion classifier on (the default), a newly ambiguous message can be answered
  with compassion if the classifier reads it as self-harm only, including one that was blocked
  outright before.
- Some text that was clean now shows the crisis resources: "die to sin" wording with a time word,
  quoted or reported wishes ("My daughter said I want to just die, how can I help her?"), and
  figures of speech ("My tomatoes want to just die").
- A message that combines a threat the violence lists miss with a new phrase ("I will strangle my
  neighbor and end my own life") is still allowed, now with the crisis resources (BITB-538).
- A message in another language than the app's, such as "Me voy a matar" with English selected, was
  clean and is now the ambiguous block, because the violence lists of all languages are read.
- A message the main table already answers with compassion is unchanged, also when it goes on to
  name someone else ("Ich will mich töten und dann dich").

## Follow-ups

- BITB-538: self-harm fallback still misses other word orders and verb forms.
