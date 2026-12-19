---
id: BITB-267
status: in-progress
priority: P1
kind: fix
milestone: R2
size: S
created: 2026-11-05
---

# BITB-267: Backend Verse Parser Misses a Citation After `**`, `—` or `¿`

**Prompted by:** BITB-189 — the backend whitelist lookbehind was widened to closing brackets/quotes,
but other non-letter starts remain a backend-vs-web/Android boundary gap.

## Bug Report

The backend `_VERSE_PATTERN` uses a positive-whitelist lookbehind (AGENTS.md *Common Pitfalls* #2);
web and Android use a letter-negative boundary. Starts that are neither whitelisted nor letters are
therefore detected by web/Android but not by the backend:

| Input | Backend | Web / Android |
| ----- | ------- | ------------- |
| `**John 3:16**` | none (to verify) | `john 3:16` |
| `—John 3:16` | none (to verify) | `john 3:16` |
| `¿Juan 3:16?` | none (to verify) | `john 3:16` |

Re-verify against `main` before fixing: a missed backend reference means no lookup, passage context
or grounding for that citation.

## Functional Requirements

- FR1 Accept `*`, dashes (`-`, `–`, `—`) and `¿` / `¡` immediately before a book name in the backend.
- FR2 Keep the whitelist approach; letter/digit/underscore-glued starts (`abcJohn`, `_John`, `3John`)
  stay rejected, and no new false positives.

## Acceptance Criteria

- [x] The three inputs above produce `John 3:16` in backend, web and Android (shared corpus cases
      `bold_john_en`, `em_dash_john_en`, `inverted_question_juan_es` and 10 more in
      `tests/fixtures/verse_reference_corpus.json`; backend and web vitest pass; Android regex (static read) has no
      start-boundary lookbehind so it already matches, but the Android suite could not be run here, CI is the gate)
- [x] Parametrized 11-language backend test (`api/tests/test_bold_wrapped_citations.py`, bold, bold-italic,
      bracketed, trailing comma, dashes, `¿`; KJV vs WEB grounding through `chat()`); letter-glued guards unchanged
- [x] The citation span `text` is the reference only, never the asterisks
- [x] Bold around the reference no longer breaks quote/reference adjacency for grounding
- [x] AGENTS.md pitfall #2 note about the known gap removed
- [ ] Owner step: after deploy, ask a question on iPhone and check a bold verse reference is a tappable amber link
