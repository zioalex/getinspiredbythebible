---
id: BITB-563
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-30
prs: []
depends_on: [BITB-558]
---

# BITB-563: The iPhone Scroll Tests Do Not Prove The Fix And Depend On Timing

## Problem

The chat jump and blank screen (BITB-558) were fixed and the owner confirmed it on the phone, but:

- The blank screen was never reproduced in a simulator, and no test was shown to fail without the fix.
- The cause (estimated row heights in a lazy list, and repeated scrolling) is inferred, not shown by removing and
  restoring it.
- The hosted tests in `ios/App/VoxQuietaTests/ChatScrollTests.swift` failed differently on successive CI runs
  before their fixed waits were replaced by waiting for a stable layout. Simulators on the CI runners can stall.
- No hosted test covers a drag or loading older messages during a fling.

iOS CI on `main` at commit 543f36b2 (2026-12-30, run 52838204301) failed on the iPad step:
`ChatScrollTests` `testALongChatOpensAtTheEndAndLoadingEarlierMessagesDoesNotMoveIt`,
`ChatScrollTests.swift:359`, "14322.0" not equal to "667.0" +/- 2.0.

## Acceptance criteria

- [ ] A test fails with the previous `LazyVStack` list and passes with the current one, or the story records why
      the simulator cannot show the fault.
- [ ] The hosted scroll tests pass 5 CI runs in a row.
