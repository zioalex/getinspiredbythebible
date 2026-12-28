---
id: BITB-448
status: done
priority: P1
kind: fix
milestone: R2
size: S
created: 2026-12-19
prs: [1456, 1535]
follow_ups: [BITB-449]
depends_on: [BITB-437]
---

# BITB-448: iPhone Shows Markdown Bold Markers Around Verse References

## Bug report

Owner, iPhone: answers show verse references as `** luca 1:1 **` / `**Luke 1:1**`. The iPhone renders
answers as plain text, so the markdown bold markers appear as asterisks (Android and web render
bold). Because of the asterisks the server also emitted no citation span, so the reference was not a
link. The backend half (the server emits the span with text exactly the reference, without
asterisks) is BITB-267, a separate PR.

## Requirements

- `**bold**` renders bold and the markers are not shown, in the bubble, in the VoiceOver label and in
  the VoiceOver label.
- Citation links survive inside or next to bold (bold + amber underline); quote styling still
  works; `Rendered.targets` indices are unchanged.
- Hand-written scan only, no regular expressions (BITB-059). Unpaired markers, `* item` / `- item`
  bullets, `***` and empty `****` stay as written.
- Citations are matched on the text with its markers (the server's `occurrence` counts literal
  matches in the original answer); markers are removed only when styled runs are built.

## Acceptance criteria

- [x] `InlineBold` scan/strip in VoxQuietaCore with tests (plain, spaces, unpaired, bullets,
      in-word, empty/long runs, CJK/Arabic/Devanagari/Korean/Cyrillic, surrogate pairs)
- [x] `MessageText.render` removes markers and bolds, links and quote look preserved
- [x] `MessageText.plainText` used for the VoiceOver label and the emptiness checks (copy by text selection uses the rendered text; the app has no copy or read-aloud button)
- [x] App tests: bold around a citation, `** luca 1:1 **`, bold across a quote, repeated
      occurrences, a bold citation in all 11 languages, no `**` left after rendering
- [x] Owner step: on a TestFlight build ask a question and check bold verse references show bold
      and tappable (needs BITB-267 deployed) (owner confirmed 2026-12-28)

## Follow-up

Android renders answers with a full markdown renderer (MarkdownText), so other markdown the iPhone still shows literally; deliberately not built
here (single `*italic*`, `#` headings, `-`/`*` list formatting, links). To be triaged as a story if
the owner wants parity; the iPhone shows these as plain text, unchanged. Filed as BITB-449.
