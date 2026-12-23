---
id: BITB-453
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-19
depends_on: [BITB-267]
---

# BITB-453: iOS Citation Occurrence Counts Matches Inside Protected Regions

**Prompted by:** BITB-267 verification.

## Bug Report

The server's `extract_citation_spans` (`api/utils/verse_parser.py`) computes `occurrence` only over
the linkifiable text: matches inside code spans, code fences, HTML comments and markdown links are
dropped before counting. The iOS `CitationRenderer` (VoxQuietaCore) counts `occurrence` over every
literal match of the span text, so a reference that also appears inside backticks (or a markdown
link) shifts which copy gets linked: the wrong copy, or none, is linked.

Note (2026-12-23): BITB-422 makes this work whenever a span's offsets verify against the message.
Only the fallback remains affected: spans without offsets, or with shifted ones (e.g. after a
mid-message trailer is stripped).

## Functional Requirements

- FR1 iOS counts `occurrence` over the same linkifiable portions as the server, without a verse regex
  (BITB-087 guard stays green).

## Acceptance Criteria

- [ ] A reference duplicated inside backticks or a markdown link before the real citation links the
      real citation
- [ ] Unit test in VoxQuietaCore for each protected region kind
