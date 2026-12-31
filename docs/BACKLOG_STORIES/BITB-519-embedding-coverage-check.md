---
id: BITB-519
status: done
priority: P2
kind: chore
size: S
created: 2026-12-27
prs: [1585]
depends_on: [BITB-516]
---

# BITB-519: Fail When a Translation Has Verses Without Embeddings

**Prompted by:** BITB-516. `audit_translation_chapters.py` checks verse rows only. Rows reloaded for a
missing book have no embedding until `create_azure_embeddings.py` runs, so semantic search can miss them
and nothing fails.

## Problem

`load_bible.py --status` prints embedding coverage per translation but never fails, and the deploy only
checks that the verse count is non-zero. A translation can load completely and still be partly invisible
to search.

## Requirements

- Add an embedding check (new `--embeddings` mode on `audit_translation_chapters.py`, or a sibling script)
  that reports verses with `embedding IS NULL` per translation and exits 1 above a threshold (default 0).
- Run it in `seed-database-post` after the embedding step, and in the scheduled check from BITB-518.
- Test with a fake session, like `scripts/test_audit_translation_chapters.py`.

## Acceptance criteria

- [x] A translation with unembedded verses fails the check with the count and translation
- [x] Wired into `seed-database-post` after embeddings are generated
- [x] Subprocess test of the script entrypoint, as for the chapter audit

## Implementation notes

- `audit_translation_chapters.py --embeddings` (with `-t` or `--all`, `--max-missing`), run in
  `seed-database-post` after "Generate Embeddings", with the same gate.
- The chapter audit step added by BITB-516 piped into `tee` without `pipefail`, so it could never
  fail the deploy. Both audit steps now set `pipefail` and exit with the audit's status.
- Running the check on a schedule moved to BITB-518.
