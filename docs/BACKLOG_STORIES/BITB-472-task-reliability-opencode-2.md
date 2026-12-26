---
id: BITB-472
status: done
priority: P2
kind: chore
size: M
created: 2026-12-23
prs: [1491]
follow_ups: [BITB-473]
---

# BITB-472: Run the task-reliability plugin on OpenCode 2

## User story

As the owner, I want the `task-reliability` plugin to work on OpenCode 2 and keep working on
OpenCode 1.18.31, so that a sandbox running OpenCode 2 reports no broken plugin from this repo
and still records and un-wedges stuck subagents.

OpenCode 2 reported "4 plugins failed": the plugin, its helpers and its tests under
`.opencode/plugin/` (V2 loads every file there), and the `opencode.json` entry
`file:///workspace/repo/...`.

## Requirements

- One entry, `.opencode/plugin/task-reliability.ts`, whose default export has `id`, `server()`
  (OpenCode 1) and `setup()` (OpenCode 2). No dependency on `@opencode/plugin`.
- Helpers, the V2 adapter and tests live in `.opencode/lib/`, which neither version loads.
- The `opencode.json` entry and the generator stay as they are.
- Inert by design: it never breaks a tool call or startup.

## What OpenCode 2 does differently (checked against the v2.6.7 source)

| Feature | OpenCode 1 | OpenCode 2 |
| --- | --- | --- |
| Subagent tool | `task` | `subagent`; returns at once, the result arrives later |
| Registry lines | bus events | `ctx.event.subscribe`; `session.execution.succeeded` → `idle`, `failed` → `error`, `interrupted` → `stop` |
| Asking | `question.asked` | `form.created` with `metadata.kind: "question"` |
| Stuck / stalled abort | `client.session.abort` | `ctx.session.interrupt` |
| Protocol in tool description | `tool.definition` hook | `ctx.tool.transform`, reworded for `sessionID` follow-ups |
| Registry default | `/workspace/.opencode/task-registry.jsonl` | `$XDG_STATE_HOME` or `~/.local/state`, then `opencode/task-registry.jsonl` |

`TASK_RELIABILITY_REGISTRY` and both threshold variables work on both.

A child is no longer watched once its run ends, and is watched again if a follow-up starts it.

## Not portable

- The hint appended to a cancelled task result. In 2.6.7 the dispatch returns before the child
  runs, and an interrupted tool call does not reach `execute.after`.

## Known limits

- A session created with a parent but never run is reported `stalled-stream` after the limit.
- Children running during a plugin reload keep a `created` line with no final status.
- Which children exist is held in memory: after a plugin reload, earlier children are not watched.
- The V2 registry is outside the project, so an agent reading it may be asked for
  external-directory permission. `.opencode/agents/orchestrator.md` still names the V1 path; the
  tool description gives the real one.
- On a machine without `/workspace/repo`, OpenCode 2 still reports the `opencode.json` entry as
  failed. It also reports `opencode-runtime-fallback@0.2.4`, a V1-only package.
- The live config gate's self-test now uses its own broken canary: with an object default,
  1.18.31 ignores extra exports, so a copy of this plugin no longer reproduces the old failure.

## Acceptance criteria

- [x] Unit tests for both adapters pass (53).
- [x] OpenCode 2.6.7 lists the plugin as `active`; no file under `.opencode/` fails to load.
- [x] With a local fake model on 2.6.7: `created`, `idle`, `asking`, `stalled-stream`, `stuck`
      and `stop` lines, a working interrupt, and the protocol in the `subagent` description.
- [x] 1.18.31 live config gate and self-test pass (the keyed dispatch step is skipped).
- [x] 1.18.31 with a fake model: a real subagent dispatch writes `created` and `idle` lines.
      The protocol in the `task` description and the V1 abort fail there, as before this story:
      moved to BITB-473.
- [x] 2.6.7 with a real free model in an OpenShell sandbox: lifecycle lines, a forced `stuck`
      abort, and a 230 s command left alone at the default thresholds.
- [x] A tool call whose arguments take long to generate is not a stall, and children of another
      location on the same server are ignored (both found in review).

## Follow-ups

- BITB-473: the V1 abort and tool-description hooks do not work on 1.18.31.

## Out of scope

Removing or changing the `opencode.json` plugin entries, porting the runtime-fallback plugin,
and the rest of the OpenCode 2 migration (BITB-370, BITB-466).
