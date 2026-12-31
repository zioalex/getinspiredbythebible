---
id: BITB-553
status: done
priority: P2
kind: fix
milestone: R2
size: S
created: 2026-12-29
prs: [1565, 1569]
follow_ups: [BITB-555]
depends_on: []
---

# BITB-553: The iPhone Offers "Find A Church" Once Per Chat

## Bug report

Owner report (2026-12-29, iPhone, latest TestFlight build): "Find a Church" comes up too often.

- It comes back after the user closes it.
- It comes back after "Continue" at the message limit.

## Root cause

`ChurchPrompt.recordInteraction` (`ios/App/VoxQuieta/Domain/ChurchFinder.swift`) copies Android's rule:

- a banner at exactly the 3rd answer;
- from the 5th answer on, `showsInlineCard = showsInlineCard || (count >= 5 && !showsBanner)`.

`dismiss()` only clears both flags. Answer 6, 7 and every later one sets the inline card again. "Continue"
(`continueSession`) resets the interaction count to 0, so the banner comes back at the 3rd answer after it, and the
card from the 5th.

The same rule is in Android `ChatViewModel.kt`.

## Requirements

Functional (owner, 2026-12-29: "once per chat"):

1. In one chat, the prompt is offered once: the banner above the input after the 3rd answer.
2. Closing it, or tapping "Find a Church", ends the offer for that chat. It does not come back on later answers, after
   "Continue" at the limit, or after the session count expires (BITB-471).
3. The inline card no longer comes back by itself. "Find a Church" from the banner still shows the card at the end of
   the chat, as now, until it is closed.
4. A new chat offers it again. Opening a saved chat from history offers nothing until a new chat starts.
5. The Settings entry still opens the church finder at any time.

Non-functional:

- iPhone and iPad; all 11 languages (no new strings).
- In memory only, per chat, as now (no new stored setting).

## Acceptance criteria

- [x] Unit tests on `ChurchPrompt`: banner at the 3rd answer; after closing it nothing comes back at answers 4 to 10;
      after "Find a Church" the card stays until closed, then nothing comes back.
- [x] Unit test: after "Continue" at the limit (count back to 0), the prompt is not offered again in the same chat.
- [x] Unit test: a new chat offers it again at its 3rd answer.
- [x] `make ios-test` and iOS CI `app-tests` pass.
- [x] Owner step: on the next TestFlight build, close the prompt and keep chatting past "Continue". It does not come
      back.

## Out of scope

- Scrolling while a reply streams: the owner confirmed BITB-547 works on the latest build.

## Follow-ups

- BITB-555: the same rule on Android.

Owner confirmed 2026-12-29 on the TestFlight build.
