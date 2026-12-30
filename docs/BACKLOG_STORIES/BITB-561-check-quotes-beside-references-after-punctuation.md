---
id: BITB-561
status: todo
priority: P2
kind: fix
milestone: R3
size: M
created: 2026-12-30
depends_on: [BITB-524]
---

# BITB-561: A Quote Beside a Reference After Punctuation Is Not Checked

**Prompted by:** BITB-524.

## Problem

Since BITB-524 the backend finds `约翰福音3:16` in `记住，约翰福音3:16：“…”`, looks it up and links it,
but quote pairing (`_PAIRING_PATTERN`, `api/utils/verse_parser.py`) still does not see it, so a
misquoted verse there is shown unchanged, as before BITB-524.

Making pairing see these references changes which reference wins a quote. Each of these has to keep
the quote with its own verse, and each broke in one of the attempts:

- `约翰福音3:16说“A”，罗马书8:28也说“B”` (also `写道`, `，`, no verb, and a passing mention after `A`)
- `“A” John 3:16; “B” Romans 8:28; Peter adds: “C” 1 Peter 5:7`
- `Matthew 6:33:\n\n"Luke's words"\nLuke 12:31` (also with `(NIV)`, `, ESV`, `KJV`, `（和合本）`)
- `约翰福音3:16说“A”，罗马书8:28\n“B”` and `…，路加福音12:31。`

## Acceptance criteria

- [ ] A misquote beside a reference after punctuation is corrected, in all 11 languages, through
      `chat()` and `chat_stream()`.
- [ ] None of the layouts above rewrites or removes a quote that is left alone or corrected today,
      tested with parallel verses (Matthew 6:33 / Luke 12:31) in keep and strip modes.
