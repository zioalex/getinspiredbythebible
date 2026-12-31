---
id: BITB-558
status: done
priority: P1
kind: fix
milestone: R2
size: M
created: 2026-12-29
prs: [1572, 1573, 1577, 1580]
follow_ups: [BITB-563]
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

## Second report: the list jumps (2026-12-29)

The owner's log from an iPhone SE-sized screen (iOS 27.2), with very tall replies, shows:

- at the end of a reply the list jumped back about 2900 points, to the previous exchange;
- the content height changed by up to 2000 points while the user was only dragging, because a lazy list
  estimates the height of rows it has not built;
- a reply appeared 27 seconds later than it had finished downloading.

The fix removes the estimated heights and most of the app's own scrolling, and updates the text less often.
Whether it also cures the blank screen is not proven; that needs the reporter's phone.

## Plan

1. Reproduce both cases in iOS CI with 10, 100 and 374 messages and record the scroll position.
2. Find the trigger by switching one mechanism off at a time. A cause counts only if removing it stops the blank and
   restoring it brings it back.
3. If CI cannot reproduce it, log the scroll measurements in the diagnostic report (builds on BITB-557).
4. Fix what the evidence shows and keep the test as a regression check.

## Requirements

1. The chat is never blank while a reply arrives, or after **+** (the welcome screen shows).
2. The reply still rests on its top (BITB-547); iPhone and iPad; all 11 languages (no new strings).

Approved by the owner for the jumping list:

3. Only the newest messages (about 10) are in the list, each with its real height. Scrolling near the top adds
   about 10 older ones automatically, with no button, and what is on screen does not move. A new chat or another
   conversation starts again with the newest ones.
4. The app moves the list by itself only when a message is sent or a chat is opened, and while a reply arrives
   only until the top of the reply reaches the top of the screen. After that, nothing moves it for that reply.
5. The user can always scroll freely. Once they drag, the list is not moved until the next send or chat switch.
6. A crisis card that arrives is still shown, and nothing moves when the message limit is reached (BITB-554).
7. A reply's text appears at once, then updates at most about every 0.1 seconds; the final text is never held back.

## Acceptance criteria

- [x] moved to BITB-563: The blank screen is reproduced by an automated test or by measurements from the reporter's phone.
- [x] moved to BITB-563: The cause is shown by removing and restoring it.
- [x] moved to BITB-563: A regression test fails without the fix and passes with it.
- [x] A long chat opens at the newest message; adding older messages does not change the distance to the end.
- [x] After a reply's top reaches the top of the screen, later text, completion and follow-ups do not move the list.
- [x] After a drag the list stays where the user left it until the next send or chat switch.
- [x] Streamed text updates at most about every 0.1 seconds and ends with the full text.
- [x] Owner step: on the next TestFlight build, scroll up through a long chat with tall replies and watch a reply
  arrive: older messages appear on their own and nothing jumps.
- [x] Owner step: on the build with the scroll logging, reproduce the blank once, scroll back and send the report.
- [x] Owner step: on the next TestFlight build, send a message and press **+** in the long conversation.

Owner confirmed on the TestFlight build with #1577 (2026-12-30): the bug is gone.

## Follow-ups

- BITB-563: the scroll tests do not show they would catch the fault, and depend on timing.
