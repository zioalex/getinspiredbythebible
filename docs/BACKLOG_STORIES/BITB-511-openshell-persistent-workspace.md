---
id: BITB-511
status: done
priority: P2
kind: chore
size: S
created: 2026-12-26
prs: [1520, 1529]
depends_on: [BITB-466]
---

# BITB-511: Keep the OpenShell sandbox workspace, and so the OpenCode sessions, when the sandbox is deleted

## Problem

OpenShell backs `/sandbox` with a volume that it owns and deletes with the sandbox. Deleting the
sandbox (`opencode.sh rm`, for example to move to a new image) therefore also deleted the repository
clone, uncommitted work and OpenCode's session database (`~/.local/share/opencode`, `HOME` is
`/sandbox`). Reported by the owner 2026-12-26.

## Requirements

- A PVC that is not owned by the sandbox survives deleting it: it holds the clone and OpenCode's
  data. The gateway reserves `/sandbox` and the volume name `workspace` (found by the owner's run
  2026-12-27), so it is mounted at `/sandbox/persist` and `~/.local/share/opencode` links into it.
- `opencode.sh rm` keeps the volume; `rm --purge` deletes it; a new sandbox with the same name
  reuses it. Any other option to `rm` is refused.
- The gateway admits only a PVC with the label `openshell.ai/sandbox-attachable: "true"`.
- The image's one `/sandbox` link (`~/.cache/pre-commit`) is restored on every start.

## Acceptance criteria

- [x] `opencode.sh` creates the PVC when missing, and passes `--driver-config-json` that mounts it
      read-write at `/sandbox` (`scripts/test_openshell_opencode.py`).
- [x] `rm` keeps the volume, `rm --purge` deletes it, an unknown option is refused.
- [x] `values.yaml` enables `allowDriverConfig` with the one-label admission rule.
- [x] README section *Workspace volume* documents the behaviour and the one-time `helm upgrade`.
- [x] Owner step: run the `helm upgrade` from `k8s/openshell/README.md` (*Workspace volume*).
- [x] Owner step: with the gateway upgraded, run `opencode.sh rm`, then `opencode.sh`; start a
      session, `opencode.sh rm`, `opencode.sh` again and check the session is listed.
- [x] Owner step: confirm in that run that `/sandbox` is writable by the sandbox user (UID 1000)
      on the empty PVC and that no `workspace-init` error shows in `openshell sandbox get dev`.

## Verified on the cluster (2026-12-27)

The owner's run found that the gateway reserves the volume name `workspace` and the mount path
`/sandbox`, so the PVC is mounted at `/sandbox/persist` (PRs 1520, 1529). With that, the sandbox
starts, the volume is writable by UID 1000, and the clone, uncommitted work and OpenCode sessions
survive `rm`.
