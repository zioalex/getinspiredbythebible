---
id: BITB-405
status: todo
priority: P2
kind: fix
size: S
created: 2026-12-10
depends_on: []
---

# BITB-405: Topic Detection Matches Inside Words ("fe" in "suffering") — and Has No Suffering Topic

**Prompted by:** the "Help me find meaning in my suffering" feedback triage.

## Root cause

- `detect_topics` (`api/chat/topics.py`) matches keywords as substrings. The Spanish keyword `"fe"`
  (faith, `topics.py:430`) fires inside "su**ffe**ring" and Italian "so**ffe**renza", so the query
  was tagged `trust`. Reproduced locally. Noted in the BITB-103 body but never filed.
- None of the 13 topics covers suffering / hardship / grief-and-meaning questions.
- Today this mislabels `topics_for_record` in retrieval-miss rows. It would also distort topic
  boosting, which is off (`topic_boosting_enabled = False`) pending BITB-116, so **this must land
  before BITB-116 measures boosting**, or the measurement includes the bug.

## Approach

1. Match keywords on word boundaries, reusing the boundary-plus-suffix matcher from
   `api/chat/topic_tagging.py`, with the existing Arabic and CJK exceptions (no spaces between words).
2. Add a `suffering` topic with keywords in all 11 languages and verse tags.
3. Parametrized test over en, it, de, es, fr, pt, ar, ru, zh, hi, ko: no false tags from substrings,
   and suffering questions tagged correctly.

## Acceptance criteria

- [ ] "suffering" / "sofferenza" no longer tagged `trust` (regression test)
- [ ] `suffering` topic detected in all 11 languages
- [ ] `verse_topics` re-populated for the new topic (owner step if it needs the production DB)
