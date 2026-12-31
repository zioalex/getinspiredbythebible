---
id: BITB-568
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-31
prs: []
follow_ups: []
depends_on: [BITB-567]
---

# BITB-568: Check a Real Subagent Dispatch in the Live Config Gate Without a Provider Key

## Problem

The gate proves that plugins and agents load, not that they work. Until BITB-567 it had a dispatch step for
1.18.31 that needed a provider key, so CI always skipped it. BITB-472 checked a dispatch on 2.6.7 by hand with
a local fake model.

## Acceptance criteria

- [ ] The gate runs one parent to subagent dispatch on the sandbox's OpenCode version against a local fake
      model, in CI, with no key.
- [ ] It fails when the task-reliability registry has no `created` and `idle` line for the child.
- [ ] It fails when the first model returns 404 and the next one in the chain is not tried.
