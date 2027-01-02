---
id: BITB-523
status: done
priority: P2
kind: fix
milestone: R3
size: S
prs: [1600]
created: 2026-12-28
follow_ups: [BITB-578, BITB-579]
depends_on: [BITB-513]
---

# BITB-523: A Prayer Beside a Verse We Have No Text For Is Removed

**Prompted by:** BITB-513.

## Problem

When a cited verse has no text in the user's translation, `grounding_unresolved_behavior` (default
`strip`, BITB-054) removes the quotation next to it, because it cannot be checked. The pairing does not
know whether the quotation is meant as the verse. In `With Philippians 4:6 in mind, you could pray:
"Lord, I give you my worries"`, the prayer disappears. How often this happens is not known.

BITB-513 keeps such prayers when the verse text is known (`introduces_prayer`,
`api/utils/loose_quote_guards.py`). It leaves this case alone, because a kept quotation here cannot be
shown beside the real verse.

## Requirements

- Keep a quotation that the sentence introduces as a prayer or the user's own words, even when the
  verse has no text.
- An invented verse quote beside an unknown verse is still removed.

## Acceptance criteria

- [x] Tests in all 11 languages for a kept prayer and a removed invented quote.
- [x] Integration tests through `chat()` and `chat_stream()`.

## Solution

In the `unresolved` branch of `_apply_quote_grounding`, a quote is left untouched (no edit, no
`Correction`) only when its reference comes first and the whole sentence around the reference fits
one closed shape (`invites_own_prayer`, `api/utils/loose_quote_guards.py`):

`LEAD` reference `FILLER`? `,`? (`and`)? `INVITATION` `TAIL`? `:` quote

- `LEAD`: a listed lead-in that marks the reference as inspiration (`with`, `inspired by`,
  `based on`, `in the light of`, ... per language).
- `FILLER`: a listed phrase after the reference (`in mind`, `in your heart`, `as a guide`,
  `을 마음에 두고`, ...). The lead may be left out only when there is one.
- `INVITATION`: a listed address to the reader or "us" to pray.

Everything else is removed as before, and the resolved path is unchanged. Lists of words to deny
were tried first and let through wordings such as `Psalm 51:10 is a prayer you can pray: "…"`.
Tests: `api/tests/test_prayer_kept_when_unresolved.py`.

### Known limits

- Natural wordings outside the lists are removed as before, for example
  `Psalm 51:10, you can pray:`, `Using Philippians 4:6 as a guide, …`, `…, you might say to God:`
  and `Du kannst mit Philipper 4,6 beten:`.
- A sentence that fits the shape is trusted, although the model might mean the verse
  (`With Psalm 51:10, you can pray: "…"`).
- Only the reference's own sentence is checked. `David wrote a beautiful prayer. With Psalm 51:10
  you can pray: "…"` keeps the quote.
  A line break or an abbreviation's full stop also ends that sentence.
- A quote the parser does not pair with this reference is outside this rule and left as on main:
  more than about 30 characters, markup or an
  apostrophe (`let's pray`) between reference and quote, Hindi with vowel signs
  there (BITB-579). A later reference can claim such a quote (BITB-578).
- The wording lists have had no native-speaker review.

## Follow-ups

- BITB-578: a reference after a prayer claims it and the prayer is removed.
- BITB-579: Hindi introductions are not paired strictly with their quotation.
