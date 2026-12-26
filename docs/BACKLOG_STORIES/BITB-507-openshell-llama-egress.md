---
id: BITB-507
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-26
prs: [1523]
depends_on: [BITB-466]
supersedes: [BITB-362]
---

# BITB-507: Allow the OpenShell Sandbox to Reach the Local llama.cpp Server

## User story

As the owner, I want the OpenShell sandbox to be able to call the privately hosted llama.cpp server
(model id `llama-cpp/gemma-4-26b`), so the agents keep a self-hosted provider option now that
KubeOpenCode is retired.

## Context

- BITB-362 (cancelled 2026-12-26) opened one egress rule to that server for the KubeOpenCode
  agent pods, as a `NetworkPolicy` in `k8s/kubeopencode/`. That rule does not apply to OpenShell.
- BITB-466 starts OpenRouter-only and the sandbox policy starts from deny-all, so the sandbox
  cannot reach a private-range host today. Nothing under `k8s/openshell/` mentions llama.
- BITB-365 (mechanical lanes on the local llama server) and BITB-490 depend on this access.
- The server address is a private-range host: read it from the committed
  `k8s/kubeopencode/networkpolicy-allow-llama-egress.yaml` by shell expansion, never copy it into
  a brief, commit message or PR text (AGENTS.md, BITB-369).

## Acceptance criteria

- [ ] An OpenShell sandbox policy (committed under `k8s/openshell/`) allows egress to that one
      host and port only, with the binaries that call it named by their paths in our image.
- [ ] `opencode run` with `llama-cpp/gemma-4-26b` answers from inside the sandbox.
- [ ] A request to any other private-range host still fails.
- [ ] `k8s/openshell/README.md` documents the policy.
- [ ] Owner step: apply the policy to the cluster.
- [ ] BITB-365 is re-checked and either moved to this setup or cancelled.

## Out of scope

Copilot and Zen providers (BITB-466, later), and the llama server itself.
