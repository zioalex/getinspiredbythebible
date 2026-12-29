---
id: BITB-558
status: in-progress
priority: P1
kind: fix
milestone: R2
size: M
created: 2026-12-29
prs: [1572, 1573]
depends_on: [BITB-554]
---

# BITB-558: The iPhone Chat Goes Blank In A Long Conversation

## Bug report

Owner reports (2026-12-29, iPhone14,6, iOS 27.2.1, build 321), in a conversation of 374 messages:

1. While a reply is arriving, the screen goes blank; scrolling down brings the text back.
2. Pressing **+** for a new chat also gives a blank screen.

The message-limit case (BITB-554) now works.

## Root cause

Not known yet. From the code: the list is a `ScrollView` with a `LazyVStack`, moved both by a `.scrollPosition`
binding and by `ScrollViewReader.scrollTo`; `scrollTo` runs on every change of the reply's text. Pressing **+** makes
no `scrollTo` call, so those calls cannot be the only cause.

## Reproduction attempts (2026-12-29)

Not reproduced in the simulator, with 10, 100 and 374 synthetic messages, pressing **+** and receiving a reply, on
iOS 18.5 and iOS 27.2 (the latter also with verse cards, follow-ups and the keyboard). Drawn share of the list area:
0.33 or more in every sample, against 0.06 with the list pushed past its end on purpose (the control; the test's
threshold of 0.005 is below that, so the control itself failed). Not covered: a real phone, a build made with the
TestFlight Xcode, a drag before the reply, the owner's real content.

## Scroll logging (2026-12-29)

The diagnostic report records the list's scroll position, content height, visible height, built rows and message
count: at reply start, first text, every 2 seconds while streaming, reply end, a new chat and the start of a drag.
Numbers only. The reproduction test is in draft PR #1572.

## Plan

1. Reproduce both cases in iOS CI with 10, 100 and 374 messages and record the scroll position.
2. Find the trigger by switching one mechanism off at a time. A cause counts only if removing it stops the blank and
   restoring it brings it back.
3. If CI cannot reproduce it, log the scroll measurements in the diagnostic report (builds on BITB-557).
4. Fix what the evidence shows and keep the test as a regression check.

## Requirements

1. The chat is never blank while a reply arrives, or after **+** (the welcome screen shows).
2. The reply still rests on its top (BITB-547); iPhone and iPad; all 11 languages (no new strings).

## Acceptance criteria

- [ ] The blank screen is reproduced by an automated test or by measurements from the reporter's phone.
- [ ] The cause is shown by removing and restoring it.
- [ ] A regression test fails without the fix and passes with it.
- [ ] Owner step: on the build with the scroll logging, reproduce the blank once, scroll back and send the report.
- [ ] Owner step: on the next TestFlight build, send a message and press **+** in the long conversation.
