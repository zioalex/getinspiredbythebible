---
id: BITB-449
status: todo
priority: P2
kind: feature
milestone: R3
size: M
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-448]
---

# BITB-449: iPhone Markdown Parity With Android (Italic, Bold-Italic, Headings, Lists, Links)

Android renders assistant answers with a full CommonMark renderer (`MarkdownText` in `ChatMessageItem.kt`).
After BITB-448 the iPhone renders only `**bold**`; the following still show literally:

- single `*italic*` and `***bold italic***`
- `#` headings
- `-` / `*` / numbered list formatting
- `[text](link)` links

## Requirements

- Render the same inline and block markdown as Android, without a verse regex and without breaking
  citation spans (spans are located on the original text, see `MessageText`).
- All 11 languages; VoiceOver reads the plain text; Dynamic Type safe.
- Keep the hand-written scanner approach (no `NSRegularExpression`/`Regex`) or use `AttributedString(markdown:)`
  only if it provably preserves citation matching.

## Acceptance Criteria

- [ ] The listed markdown renders on iPhone like on Android, citation links intact
- [ ] Cross-language tests (en, it, de, es, fr, pt, ar, ru, zh, hi, ko)
- [ ] Owner step: compare one long answer with lists and headings on iPhone and Android
