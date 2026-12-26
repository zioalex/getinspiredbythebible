---
id: BITB-435
status: todo
priority: P2
kind: feature
milestone: R3
size: M
created: 2026-12-18
prs: []
follow_ups: []
depends_on: []
---

# BITB-435: Previous/Next Chapter and an Offline Chapter Cache on Web, Android and iOS

Found while planning BITB-429 slice P3 (iOS chapter reader). The chapter reader opens one chapter
behind a citation; the person cannot step to the previous or next chapter without closing the sheet,
and only iOS keeps opened chapters for offline reading (a plain-file cache since P3).

## Problems

- No client has previous/next chapter in the chapter reader (web `ChapterModal.tsx`, Android
  `VerseDetailBottomSheet.kt`, iOS `VerseSheet.swift`).
- Web and Android need the network every time a chapter is opened; iOS reads an opened chapter offline.

## Acceptance Criteria

### All clients

- [ ] Previous/next buttons in the chapter reader load the neighbouring chapter in the selected
  translation, with the same loading, error and retry states. The first chapter of a book has no
  previous button and the last has no next button (chapter counts come from the existing chapter
  response or the book list; if the API lacks them, file a backend story first).
- [ ] The button labels (and their accessibility labels) are authored in all 11 languages, reviewed
  by a native speaker (new strings: there is no Android key to reuse yet).
- [ ] Tests per client: neighbour request uses the selected translation and the English book name,
  boundaries hide the button, retry works.

### Web

- [ ] Previous/next in `ChapterModal.tsx`.
- [ ] A chapter already opened is readable without network (cache keyed by translation + English
  book + chapter, bounded, least recently read evicted); otherwise the offline message.

### Android

- [ ] Previous/next in `VerseDetailBottomSheet.kt`.
- [ ] The same offline cache (bounded, least recently read evicted) behind `loadChapter`.

### iOS

- [ ] Previous/next in `VerseSheet.swift`; neighbouring chapters read through the existing
  `ChapterCache` (100 files, oldest read removed first).

## Notes

- iOS reference for the cache: `ios/App/VoxQuieta/Data/Local/ChapterCache.swift`.
- Parity registry row `chapter-reading` points here.
- BITB-428 added previous/next chapter to the iPad reader pane only (`ReaderPaneView`, via
  `VerseSheetViewModel.selectNeighbourChapter`); the iOS sheet, web and Android still lack it, and the pane's
  next button has no last-chapter limit until chapter counts exist (a chapter past the end shows the retry state).
