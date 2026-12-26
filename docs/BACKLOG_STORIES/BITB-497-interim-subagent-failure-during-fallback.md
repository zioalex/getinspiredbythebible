---
id: BITB-497
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-26
---

# BITB-497: A subagent is reported failed before its fallback answers

## Problem

With `opencode-runtime-fallback@0.3.1` on OpenCode 2.6.7, when a background subagent's model
fails, the parent first gets `<background-result state="error">` (429) or `state="cancelled">`
(no first token), then `state="completed"` with the backup model's answer. The task-reliability
registry shows the same order: `error` or `stop`, then `idle`.

The task-reliability text on the `subagent` tool tells the parent to send a follow-up when a
child is reported failed or interrupted. A parent that does so at once repeats work that the
fallback is already doing.

The plugin's README says the outcome is delivered once, and names 2.0.28 as the newest version
it was checked against.

Seen with a local fake model. On 1.18.31, where 0.3.1 replaces the `task` tool, a child that got
429 handed the backup's answer to its parent, with no interim failure. That run used a reduced
config without the task-reliability plugin, which is still not checked there.

## Acceptance criteria

- [ ] A parent is not told to follow up while a fallback for that child is still running.
- [ ] A subagent fallback with task-reliability loaded is checked on 1.18.31, or the 1.18.31 pod is retired (BITB-489).
