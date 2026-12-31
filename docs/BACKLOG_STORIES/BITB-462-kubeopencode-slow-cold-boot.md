---
id: BITB-462
status: cancelled
priority: P2
kind: chore
size: M
created: 2026-12-22
depends_on: [BITB-461]
---

# BITB-462: Find why the default-wf2 cold boot is slow and memory-hungry

**Cancelled (2026-12-26):** KubeOpenCode is no longer used (archived upstream 2026-12-01; owner stopped all KubeOpenCode activity). Closed without completing the remaining work; removal of the deployment is tracked in BITB-489.

Observed 2026-12-22 (BITB-461): about 121 s from `bootstrapping` to `init` against a probe
budget of roughly 134 s seen that day, and one spike to the 4Gi limit. `default-wf3`, with an
almost empty workspace, boots fine, but it is not a clean control.

Candidates, none proven: the workspace (3.3G, `workspaceDir` is the volume root), the session
database (`opencode.db`, about 620MB plus an 83MB WAL), plugin loading.

## Acceptance criteria

- [ ] Time to Ready measured before and after each change, one change at a time
- [ ] Regenerable folders in the workspace tried (`node_modules`, `.venv`, `.next`, caches)
- [ ] Session database backed up before any pruning
- [ ] Cause recorded, with a guard against it coming back
