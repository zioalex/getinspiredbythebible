---
id: BITB-572
status: todo
priority: P2
kind: chore
size: S
created: 2027-01-01
prs: [1593]
depends_on: [BITB-558]
---

# BITB-572: Stabilise the iOS Chat Scroll Test That Fails at Random in CI

## Problem

`ChatScrollTests.testALongChatOpensAtTheEndAndLoadingEarlierMessagesDoesNotMoveIt`
(`ios/App/VoxQuietaTests/ChatScrollTests.swift`, added with the BITB-558 fix, PR 1577) fails at random in the
`App build and test (macOS)` job of `ios-ci.yml`, and a job re-run usually passes. Observed 2026-12-31 and
2027-01-01, none of them on a change to `ios/App`:

- the release-please branch, 2026-12-31 21:00 UTC and 2027-01-01 00:16 UTC (two runs, same test);
- PR 1583, 2027-01-01 00:40 UTC, on a docs-only commit; attempt 2 of the same run passed.

It costs a re-run each time and trains reviewers to ignore a red iOS check, which is how a real failure gets
through. The failing assertion is the last one (`distanceFromEnd(list)` equals the distance before loading earlier
messages, within 2 points). In the logged run it was 14322 against 667, and the recorder trail shows why: the
content grew from 11136 to 24791 points while the scroll offset stayed at 10469, so the reading position was **not**
compensated for the rows added above it.

That is either a race in the test (it measures while the list is still being laid out; `settle()` waits for one
second of no change, and the simulators in CI can stall for tens of seconds) or a real intermittent race in the
list controller's anchor restore, which would mean the chat can jump when older messages load. The trail does not
say which. The answer decides whether this stays a chore or becomes a product fix.

## Requirements

- Reproduce the failure: run the test in a loop on the CI simulator image (for example a temporary workflow run
  with the test repeated 50 times, or `xcodebuild test -test-iterations 50 -run-tests-until-failure`), keeping the
  `ScrollRecorder` trail of the failing iterations.
- Decide from that trail: test race or controller race.
  - Test race: make the test wait on an observable condition (the anchor restored, or the layout pass finished)
    instead of a quiet period, and keep the three assertions.
  - Controller race: file a `fix` story with the trail and fix it there. This test stays as its regression test.
- The test must not be skipped, disabled or loosened to get green.

## Acceptance criteria

- [ ] The failure is reproduced and the trail of a failing run is attached to this story.
- [ ] The cause is recorded here: test race or controller race.
- [ ] If the cause is the test: it passes 50 iterations in a row on the CI simulator. If it is the controller: a
      `fix` story is filed and linked in `follow_ups`.
- [ ] `ios-ci.yml` `app-tests` stays green over ten consecutive runs on unrelated changes.

## Out of Scope

- Retrying failed iOS tests automatically in CI. That hides the real failures this story is about.
