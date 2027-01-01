---
id: BITB-489
status: todo
priority: P3
kind: chore
size: M
created: 2026-12-26
prs: [1523]
depends_on: [BITB-466]
---

# BITB-489: Retire the KubeOpenCode deployment

## Story

As the owner, I no longer use the KubeOpenCode pod (archived upstream on 2026-12-01), so I want its
files and tooling out of the repository.

## Found in the code

- `k8s/kubeopencode/` (manifests, dev image, runbook). `k8s/openshell/` work started from
  `k8s/kubeopencode/dev-image/`, so check for references before deleting.
- `Makefile` target `sync-opencode-configmap` and `scripts/sync-opencode-workspace.sh`.
- `scripts/test_kubeopencode_manifests.py`.
- `AGENTS.md` sections that describe the pod.

## Acceptance criteria

- [ ] The files and targets above are removed or rewritten, with no dangling references.
- [ ] BITB-370 is marked superseded; BITB-282, BITB-462 and BITB-463 are closed if they no longer
      apply.
- [ ] Owner step: delete the KubeOpenCode resources from the cluster.
