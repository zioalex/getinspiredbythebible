---
id: BITB-554
status: done
priority: P2
kind: fix
milestone: R2
size: S
created: 2026-12-29
prs: [1565, 1570, 1575]
depends_on: [BITB-547]
---

# BITB-554: The iPhone Shows A Blank Chat At The Message Limit

## Bug report

Owner report (2026-12-29, iPhone, latest TestFlight build): at the 10-message limit, the screen shows only the two
buttons ("Continue" and "New session"). The rest of the screen is blank. The chat and the limit notice appear only
after a scroll up or a tap on the screen.

## Root cause (from the code; no iPhone to check it on here)

At the limit, `ChatViewModel.reachSessionLimit()` appends a short notice with role `.assistant` (kind `.notice`).
The new message count makes `MessageList.scrollToEnd` scroll to it. `ChatScrollRule.anchor(for:)` returns `.top` for
every assistant message (BITB-547), so the list tries to put the top of this one-line notice at the top of the screen.
The rule's own comment assumes a short reply cannot scroll that far, but in a `LazyVStack` it does: the view lands
past the end of the content and shows blank space. In the same update, `BreakBanner` replaces the input bar and the
list changes height. A touch makes the scroll view snap back inside its content, which matches the report.

## Requirements

1. When the limit is reached, the end of the chat is on screen: the last answer and the limit notice sit just above
   the two buttons, with no blank space and no touch needed.
2. A normal reply keeps resting on its top (BITB-547).
3. iPhone and iPad, portrait and landscape; all 11 languages (no new strings). VoiceOver reads the notice and the two
   buttons.

## Second report (owner, 2026-12-29)

The screen still went blank as the 10th answer finished, and only a scroll brought the text back. The keyboard was
not involved. Second fix: no notice bubble is added to the thread; the "take a break" text is shown in the banner
with the two buttons, and the list is not scrolled when the limit is reached. The cause has not been reproduced
(no simulator here), so the owner step below decides.

## Acceptance criteria

- [x] `ChatScrollRule`: a notice message is anchored at `.bottom`; a normal reply stays `.top`; a question stays
      `.bottom` (unit tests).
- [x] No notice is added to the thread and the list is not scrolled at the limit; the banner shows the notice (the notice
      has unit tests; the scrolling has none and is for the owner step; replaces the earlier extra scroll).
- [x] `make ios-test` and iOS CI `app-tests` pass (green on the merge of #1570).
- [x] Owner step (confirmed working 2026-12-29): on the next TestFlight build, reach the limit. The chat and the notice show above the two buttons
      with no touch.
