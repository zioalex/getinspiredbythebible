---
id: BITB-405
status: done
priority: P2
kind: fix
milestone: R2
size: S
created: 2026-12-10
prs: [1409, 1480]
follow_ups: [BITB-411, BITB-412]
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

## Spec (owner decisions, 2026-12-10)

- **Match scope: the user's language only.** `detect_topics` uses the request language's keywords
  with the existing whole-word + bounded-suffix matcher from `api/chat/topic_tagging.py`
  (Arabic keeps its substring exception). Keywords of other languages are no longer checked.
- **`suffering` topic in the same 7 languages as the other topics** (en, it, de, es, fr, pt, ar).
  ru, zh, hi and ko stay without topic keywords (BITB-264).

### Functional requirements

1. `detect_topics(message, language)` takes the request language. For a language with no topic
   keywords (ru, zh, hi, ko, or unknown) it returns `[]`.
2. Matching reuses `topic_tagging`'s per-language whole-word matcher, built once per language and
   cached. The corpus-only `CORPUS_KEYWORD_DENYLIST` does **not** apply to queries.
3. Every caller passes the language: `ChatService._detect_topics` (topic boosting),
   `topics_for_record` (retrieval-miss rows), and the search eval (`api/search_eval/runner.py`,
   `loader.py`, which have `case.language`).
4. New topic `suffering` (hardship, pain, trials, affliction, "why does God allow…"), keywords in the
   7 languages; inflections are covered by the matcher's suffix allowance.
5. The `topics` table gets a `suffering` row: an Alembic revision (`api/alembic/versions/`, next
   after `r0010`, `INSERT … ON CONFLICT (name) DO NOTHING`) plus the seed lists in
   `scripts/init.sql` and `scripts/migrations/004_add_topic_boosting_schema.sql`, so
   `scripts/populate_verse_topics.py` (which refuses to run with a missing row) keeps working.

### Non-functional requirements

- Query-side matching stays well under 10 ms (it runs on every chat turn when boosting is on).
- `suffering` must stay under the 25% corpus-coverage guideline per translation
  (`api/tests/test_topic_coverage_guard.py`).

### Acceptance criteria

- [x] "Help me find meaning in my suffering" (en) and "sofferenza" (it) are no longer tagged `trust`; both are tagged `suffering`
- [x] A parametrized test over all 11 languages (en, it, de, es, fr, pt, ar, ru, zh, hi, ko): suffering questions tagged in the 7 keyword languages, `[]` in ru/zh/hi/ko, and no tag from a keyword that only appears inside another word
- [x] A keyword of another language no longer tags a message (e.g. French "but" in an English message)
- [x] All callers pass the language (tests for the chat service and `topics_for_record`)
- [x] Alembic revision adds the `suffering` row idempotently; migration test passes
- [x] Coverage guard passes with `suffering` included
- [x] Owner step: after deploy, the "Populate Verse Topics" step of `azure-deploy.yml` tags verses for `suffering` (check its log; Arabic should be a small share of verses, see BITB-412)
  Done 2026-12-22 ([run 51195393026](https://github.com/zioalex/getinspiredbythebible/actions/runs/51195393026)): 1,849 verses tagged, Arabic 161 of 31,102 (0.5%). Portuguese came out at 0.1%, against 0.88% measured before the merge.

## Verification

Three build rounds, two independent verifier runs (round 1 FAIL on Arabic and Italian keyword
collisions, round 2 PASS), then a keyword polish round checked by re-running the verifier's probe:
false positives 21/63 → 15/63, misses 25/70 → 8/70. Corpus coverage for `suffering` (KJV 1.18%,
de 0.47%, it 0.59%, fr 0.86%, pt 0.88%); es and ar could not be measured (BITB-412). The DB-backed
r0012 migration test runs in CI only (no pgvector in the sandbox).

## Follow-ups

- BITB-411: labelled precision/recall set, remaining idioms and missed phrasings, KJV "suffer" = "permit"
- BITB-412: broken es/ar sources in the coverage script

### Out of scope

- Topic keywords for ru, zh, hi, ko (BITB-264).
- Deciding whether to switch topic boosting on (BITB-116, which depends on this story).
