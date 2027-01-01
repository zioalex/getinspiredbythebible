---
id: BITB-567
status: done
priority: P2
kind: chore
size: M
created: 2026-12-31
prs: [1589]
follow_ups: [BITB-568]
depends_on: [BITB-280]
---

# BITB-567: Run the Live Config Gate on the Sandbox's OpenCode Version

## Problem

The live config gate booted OpenCode 1.18.31, the version of the retired KubeOpenCode pod. The OpenShell
sandbox runs 2.6.7, which has another plugin loader and config reader. The gate could pass while the
sandbox rejected the config, as with the fallback plugin in BITB-496. 1.18.31 is also the version with
the npm audit stall (BITB-427).

## Change

- The gate reads the version from `ARG OPENCODE_VERSION` in `k8s/openshell/image/Dockerfile`, and CI runs it
  when that file changes.
- It starts a scratch `opencode serve` on the checkout and asks it for its plugins and agents. No model is
  called. It fails on a plugin that does not load (npm plugins included, which were only a warning), a
  config value that is skipped, or a missing agent.
- The self-test injects each kind of defect.
- Dropped with 1.18.31: the check against the pod manifest, and the subagent dispatch, which needed a
  provider key and never ran in CI (BITB-568).

## Found on the way

2.6.7 skipped the whole `llama-cpp` provider because of `chunkTimeout: false`. It accepts `false` for the other
two timeouts. The generator now writes one hour. Whether the model answers is still BITB-507.

## Acceptance criteria

- [x] `make test-opencode-config-live` and the self-test pass on 2.6.7, each boot in under 15 seconds.
- [x] The gate fails on each of: `opencode-runtime-fallback@0.2.4`, the pod-only plugin path, a
      `task-reliability.ts` without a default export, and `chunkTimeout: false`.
- [x] A slow npm plugin is waited for, not reported as missing.
- [x] Unit tests cover the gate's own logic; README and AGENTS.md describe the new gate.

## Follow-ups

- BITB-568: a subagent dispatch check that needs no provider key.
