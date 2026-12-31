---
id: BITB-382
status: in-progress
priority: P2
kind: chore
size: S
created: 2026-12-03
prs: [1589]
depends_on: [BITB-280]
---

# BITB-382: opencode Live Config Gate Fails Intermittently, on `main` Too

**Found by:** the BITB-274 PR (#1338). That PR only touches `Makefile`, `scripts/**` and docs, and it
triggers `opencode-ci.yml` through the `Makefile` path filter.

## Problem

`opencode Live Config Gate` (`make test-opencode-config-live`, BITB-280) fails without any config change.
Push runs on `main` failed on 2026-12-02 (runs 46975170726 and 46991529647). PR #1338 failed 5 times and
passed 3 times on equivalent heads between 2026-12-02 01:16 and 23:13 UTC. Two signatures:

1. **Pre-init stall, then the retry fails at once.** Step `[7/8]` logs
   `scratch boot stalled before instance init (known transient: npm plugin resolution); retrying once`, then
   `GATE FAILED: scratch instance never reached init` about **2 seconds** later. `boot_with_retry` in
   `scripts/test-opencode-config-live.py` reuses the same scratch directory. The second `opencode run` seems to
   exit immediately instead of booting, so the single retry does not actually retry. Likely causes are a
   leftover lock or a half-written state in the scratch dir from the killed first attempt. This is not
   confirmed.
2. **Runner killed mid-boot.** `make: *** [...] Terminated`, exit code 143,
   `The runner has received a shutdown signal` during `test-opencode-config-live` or
   `test-opencode-config-live-selftest`. The job hangs until something kills it.

A red required-looking check on unrelated PRs teaches people to ignore it. That defeats the purpose of
BITB-280.

## Acceptance criteria

- [x] Superseded by BITB-567: every attempt now starts in a fresh scratch directory.
      Root cause of the instant-fail retry found from a kept scratch log (the gate already keeps
      `/tmp/opencode/live-gate-*`; upload it as an artifact on failure)
- [x] The retry boots from a fresh scratch directory (or clears the stale state), with a bounded wait
- [x] Each boot attempt and the whole job have explicit timeouts, so a hang fails with a clear message
      instead of a runner shutdown
- [x] The gate still fails on the 18:51 bug class (`make test-opencode-config-live-selftest` stays green)
- [ ] 10 consecutive green runs of the gate on an unchanged config (e.g. via `workflow_dispatch`)
