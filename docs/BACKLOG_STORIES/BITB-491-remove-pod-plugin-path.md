---
id: BITB-491
status: done
priority: P3
kind: chore
size: XS
created: 2026-12-26
prs: [1506]
follow_ups: [BITB-489, BITB-490]
---

# BITB-491: Remove the pod-only plugin path from opencode.json

## Problem

`opencode.json` listed `file:///workspace/repo/.opencode/plugin/task-reliability.ts`, a path that
exists only in the KubeOpenCode pod. In an OpenShell sandbox OpenCode reported it as a failed
plugin. The owner no longer uses the pod.

## Acceptance criteria

- [x] The generated config names no plugin by an absolute path, and a test enforces it.
- [x] The plugin still loads from the checkout's `.opencode/plugin/` (seen in the owner's sandbox).

## Follow-ups

- BITB-489: retire the rest of the KubeOpenCode deployment.
- BITB-490: regenerating the config can add a stray `_cached_at` field.

The live-config gate (`make test-opencode-config-live`) load-checks only plugins the config lists, so
it no longer load-checks task-reliability. The unit tests (`make test-opencode-plugin`) still do.
