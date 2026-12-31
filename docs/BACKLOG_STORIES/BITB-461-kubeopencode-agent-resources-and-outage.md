---
id: BITB-461
status: cancelled
priority: P1
kind: chore
size: S
created: 2026-12-22
prs: [1476]
follow_ups: [BITB-462, BITB-463, BITB-464]
---

# BITB-461: Agent resource limits after the cold-boot outage

**Cancelled (2026-12-26):** KubeOpenCode is no longer used (archived upstream 2026-12-01; owner stopped all KubeOpenCode activity). Closed without completing the remaining work; removal of the deployment is tracked in BITB-489.

## Bug report

`default-wf2` and `default-wf3` were `Not Ready` (the `ServerHealthy` condition had been False
since 2026-12-17). Found and fixed on 2026-12-22:

1. The `ghcr-pull` token had expired. Both agents were in `ImagePullBackOff` with a `403`,
   including on the public devbox image. Replacing the secret fixed it.
2. `default-wf3` then became Ready (after six restarts, once `default-wf2` was suspended).
3. `default-wf2` cold-booted badly: memory climbed from about 1GB to the 4Gi limit in about
   15 s and it was OOMKilled; a later boot was killed by the startup probe (BITB-282). The
   boot that succeeded took about 121 s from `bootstrapping` to `init`, on a 2-CPU node.

Removing 19 clean worktrees and a cache took the `wf2` workspace from 7.4G to 3.3G. The root
cause of the slow boot and the memory spike is **not** established (BITB-462).

## Change

`spec.podSpec.resources` on both Agents: requests 500m CPU / 1Gi, memory limit 6Gi. The 6Gi
is headroom, not a measured peak: 4Gi cut the spike off.

## Acceptance criteria

- [x] Both manifests set the same resources, and a test pins them
- [x] README documents the values, how to apply them and what to check when Not Ready
- [ ] Owner step: `kubectl apply` the `wf3` manifest, wait for Ready, then `wf2`
- [ ] Owner step: note the time to Ready for each, and whether either was OOMKilled or probe-killed
- [ ] Owner step: note when the new `ghcr-pull` token expires and set a reminder
- [ ] Owner step (optional): give the node more than 2 CPUs if it is a VM

## Follow-ups

- BITB-462: find why the `wf2` cold boot is slow and memory-hungry
- BITB-463: `kubeopencode-server` fails its readiness check
- BITB-464: get told when an agent is down or a token is about to expire
- Probe budget: already BITB-282. opencode 2.x: already BITB-370.
