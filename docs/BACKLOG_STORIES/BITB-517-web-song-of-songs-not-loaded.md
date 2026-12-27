---
id: BITB-517
status: done
priority: P1
kind: fix
milestone: R3
size: XS
created: 2026-12-27
depends_on: [BITB-516]
prs: [1463]
---

# BITB-517: `web` Has No Song of Solomon: the getBible Source Names It "Song of Songs"

**Found by:** `audit_translation_chapters.py --db --all` against production (BITB-516, PR 1463):

```text
Chapter audit for 'web'
  unmapped source books (loader skips them ...): Song of Songs
  missing books: Song of Solomon
```

## Problem

`web` is configured with `book_names: None` in `scripts/translations.py`, so `load_bible.py` uses the
source's book names as they are. getBible names the book "Song of Songs", which is not a canonical
name (ours is "Song of Solomon"), so the loader skips it as an unknown book. English chapter and
verse lookups for Song of Solomon in `web` therefore 404. Same class as the `cuv`/`krv` gap in BITB-516.

## Requirements

- Map the source name to the canonical one for `web`. Done with a new `source_book_aliases` config key
  (not `book_names`, which `get_localized_book_name` reads as "this translation is localized", so
  it would have labelled Song of Solomon "Song of Songs" in English).
- Re-load the book: `python scripts/load_bible.py --translation web --books "Song of Solomon"`.
- Pin the real feed name in a test, like the `cuv`/`krv` names in `scripts/test_audit_translation_chapters.py`.

## Acceptance criteria

- [x] `web` Song of Solomon maps (`map_book_name`, the loader and the audit all use the alias)
- [x] Test pins `Song of Songs` -> `Song of Solomon` for `web` only, and that web stays unlocalized
- [x] **Owner step:** after the reload, `audit_translation_chapters.py --translation web --db` is `complete` (2026-12-27: all 13 translations complete, exit 0)
- [x] **Owner step:** run the reload above against production, then generate embeddings
