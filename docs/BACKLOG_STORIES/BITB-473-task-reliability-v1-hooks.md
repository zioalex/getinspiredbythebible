---
id: BITB-473
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-23
---

# BITB-473: task-reliability cannot abort or describe on OpenCode 1.18.31

## Problem

Seen while verifying BITB-472, with a fake model on 1.18.31; neither hook was changed there.

- The watchdog writes `stalled-stream` but the child's stream stays open. Likely cause, not
  tested: `abortSession` sends `path: { sessionID }`, the 1.18.31 SDK type expects
  `path: { id }`.
- The `task` tool description does not carry the recovery protocol (`tool.definition` handler).

## Acceptance criteria

- [ ] On a real 1.18.31, a stalled child's stream is closed by the watchdog.
- [ ] The `task` description carries the protocol, or the hook is removed.
- [ ] Not worth doing if the OpenCode 1 agents are retired first (BITB-370, BITB-466): cancel.
