---
id: BITB-521
status: done
priority: P2
kind: chore
size: S
created: 2026-12-28
prs: [1531, 1534]
depends_on: [BITB-466, BITB-496]
---

# BITB-521: Load the runtime-fallback plugin in the OpenShell sandbox without npm

## Problem

The sandbox still reports `opencode-runtime-fallback@0.3.1` as "Plugin failed to load" after
BITB-496 (owner, 2026-12-28), so `fallback_models` does nothing there. OpenCode downloads npm
plugins on first use, and no sandbox policy or provider opens the npm registry. Reproduced outside
the sandbox with OpenCode 2.6.7 and the committed config: with npm blocked the plugin fails with
`NpmInstallFailedError`; with npm reachable, or the plugin already cached, it loads. Confirmed
by the owner on 2026-12-28: with the new image the plugin loads in the sandbox.

## Fix

The image carries the plugin, installed by OpenCode itself at build time, and `opencode.sh` links it
into OpenCode's cache on every start. The sandbox stays closed to npm (the alternative, opening the
registry in the policy, gives the agent a package registry).

## Acceptance criteria

- [x] The image build installs the plugin and fails unless it starts as UID 1000 with npm closed.
- [x] `opencode.sh` links it on every start, also over the empty directory of a failed download, and
      does nothing on an older image.
- [x] A test fails when the image and `opencode.json` name different plugins.
- [x] README documents the behaviour and how to change the version.
- [x] Owner step: after the merge and the image publish job, run `opencode.sh rm`, then
      `opencode.sh`, and check that the plugin is no longer reported as failed.
