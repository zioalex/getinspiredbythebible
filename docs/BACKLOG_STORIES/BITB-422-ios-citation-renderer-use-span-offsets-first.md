---
id: BITB-422
status: done
priority: P2
kind: fix
size: S
milestone: R2
created: 2026-12-14
prs: [1484]
depends_on: [BITB-087]
---

# BITB-422: iOS Citation Renderer Links the Wrong Copy When the Server Skips a Reference

Found by the BITB-087 slice 1 verifier. `CitationRenderer` ignores the server's UTF-16 offsets and
finds the Nth literal match of each span's `text`. The server counts `occurrence` only among
references it accepted, so when it rejects an earlier copy the iOS link lands on the wrong one.

Example: `"**John 3:16** says love. Later, John 3:16 again."` — the server returns the span for the
second copy (occurrence 0, because the bold copy is rejected by its boundary rule, BITB-267), and
iOS links the first. The same happens for a copy inside a code span, a markdown link or an HTML
comment (the server skips those protected regions). The verse is the same, so the link opens the
right verse, but it sits in the wrong place, and in contrived glued text (`John 3:161 John 3:16`)
a link can be lost. Fuzzed against the real server: about 3.8% of generated messages hit this.

Note (2026-12-23): the bold example above is stale since BITB-267 (#1458): the server now accepts
the bold copy and returns a span for both. The code span, link, HTML comment and glued-text cases
still apply.

## Fix

Use the span's `start`/`end` (UTF-16 offsets, via `String.Index(utf16Offset:in:)`) when the substring
at those offsets equals `text`; fall back to the current text + `occurrence` search otherwise, as the
web client does (`frontend/src/lib/citationSpans.ts`, `resolveSpan`). This reverses BITB-087's
"offsets deliberately not used" decision, which is why it is its own story.

## Acceptance Criteria

- [x] Offsets are used first when they verify; corrupt or mismatched offsets fall back to text search.
- [x] Regression tests: bold-then-plain, code span, markdown link, HTML comment, glued digits, all
      11 languages, emoji/surrogate prefixes.
- [x] The BITB-087 "Remaining gaps" note is removed once this lands.

## Out of Scope

Rendering markdown itself.
