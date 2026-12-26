---
id: BITB-496
status: done
priority: P2
kind: chore
size: XS
created: 2026-12-26
prs: [1510]
follow_ups: [BITB-497]
---

# BITB-496: Load the runtime-fallback plugin on OpenCode 2

## Problem

The OpenShell sandbox (OpenCode 2.6.7) reports `opencode-runtime-fallback@0.2.4` as failed, so
`fallback_models` does nothing there. The server log gives the cause: `Plugin must export a
default definition with an id and an effect or setup function`. 0.2.4 is an OpenCode 1 plugin.

## Fix

Pin `opencode-runtime-fallback@0.3.1`, which supports OpenCode 2 and OpenCode 1.18.29 or later.
The options and the per-agent `fallback_models` lists stay as they are.

## Behaviour change on OpenCode 1

0.3.1 has `foreground_task_fallback` on by default. On OpenCode 1 this replaces the built-in
`task` tool with the plugin's own, which still asks for the `task` permission but does not
support background tasks. It is left on, because OpenCode 2 needs it to hand a recovered
subagent answer back to the parent.

## Known limits

- A one-shot `opencode run` exits with the first model's error before the fallback answers.
- On 2.6.7 the parent gets an error or cancelled result for a subagent before the backup
  model's completed one (BITB-497).
- On 1.18.31 a subagent fallback was run only without the task-reliability plugin, on a reduced
  config (BITB-497).
- On OpenCode 1 the replacement `task` tool can resume a child only from its original parent
  session, and fails a child that ends without text (from reading the code).

## Acceptance criteria

- [x] 2.6.7 loads 0.3.1 and the repository plugin with the committed config.
- [x] 2.6.7 with a local fake model: after a 429, the backup model's answer is in the session.
- [x] 2.6.7 with a local fake model: a subagent whose model returns 429 or hangs gets the
      backup's answer to its parent, with the task-reliability plugin loaded.
- [x] 1.18.31 loads 0.3.1, and the live config gate passes (the keyed dispatch step is skipped).

## Follow-ups

- BITB-497: interim subagent failure on OpenCode 2, and subagent fallback on 1.18.31.
