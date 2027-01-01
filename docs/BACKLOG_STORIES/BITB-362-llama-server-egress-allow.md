---
id: BITB-362
status: cancelled
priority: P2
size: S
created: 2026-11-26
prs: [1342]
---

# BITB-362: Allow Agent-Pod Egress to the llama.cpp LLM Provider (Supplemental Strict-Tier LAN Opt-In)

**Cancelled (2026-12-26):** KubeOpenCode is no longer used (archived upstream 2026-12-01; owner stopped all KubeOpenCode activity). Closed without completing the remaining work; removal of the deployment is tracked in BITB-489.

## User story

As the owner of the KubeOpenCode home cluster, I want opencode to use the
privately-hosted llama.cpp server (an OpenAI-compatible endpoint serving
`unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_M`, model id `llama-cpp/gemma-4-26b`)
as an LLM provider, so the agents get a self-hosted provider option — without
opening the LAN.

## Context

- The strict tier (`agent-egress-strict`, BITB-152) denies RFC1918/link-local/
  loopback destinations by construction: its public-internet rule carries the
  `except` list. The llama server is a private-range host, so agent pods cannot
  reach it and `llama-cpp` provider calls from opencode fail.
- `docs/SECURITY-KUBEOPENCODE.md` → *LAN opt-in* prescribes the fix pattern:
  "Add a supplemental NetworkPolicy opening only that IP:port." Nothing
  realized that pattern in the repo until this story.
- Applying anything to the cluster is an owner action: the agent pod has no
  kubectl egress to the API server and no write on `networkpolicies` — the
  operator-only boundary that keeps the strict tier meaningful.

## What this PR delivers

1. `k8s/kubeopencode/networkpolicy-allow-llama-egress.yaml` — `agent-egress-llama`,
   namespace `kubeopencode-system`, sibling tier labels
   (`app.kubernetes.io/part-of: kubeopencode`, `kubeopencode.io/tier: strict`),
   `podSelector` identical to `agent-egress-strict`; ONE egress rule to ONE
   `ipBlock` peer — the llama server host as a single `/32` — with a single
   ports entry, TCP/8080. Nothing broader: no other port, no wider CIDR, no
   other pods.
2. T9 tests in `scripts/test_kubeopencode_netpol.py` pin the scope so it cannot
   drift: a supplemental may never be a pod's only egress policy, never select
   pods no tier policy covers, must stay one-rule/one-peer/`/32`/one-port, must
   select agent pods exactly as the agent tier does, and must carry the tier
   metadata. The T1 partition tests now assert over the tier policies only
   (supplementals stack on top of the partition).
3. Docs: a Files row and the apply order in `k8s/kubeopencode/README.md`, plus
   the *What strict allows* list, the *LAN opt-in* section and the rollout
   order in `docs/SECURITY-KUBEOPENCODE.md` — the new manifest applies with
   the other allow-policies, BEFORE `networkpolicy-default-deny.yaml`.
4. A repeatable pre-merge test, `make verify-llama-egress`
   (`scripts/verify-kubeopencode-netpol.sh --llama-only`, reusing the
   BITB-152 live harness): ONE agent-labeled probe pod must get **HTTP 200**
   from the provider's OpenAI-compatible `/v1/models`. The probe target is
   extracted from the committed manifest at runtime — never hardcoded — with
   a `LLAMA_TARGET` env override for portability. The full
   `verify-kubeopencode-netpol` suite is unchanged in semantics (it is also a
   regression suite; requiring llama reachability would break it for runners
   without LAN access). The T9 static tests pin the harness: target present in
   the Makefile, extraction matches the manifest (`--print-llama-target`),
   agent-label probe + `/v1/models` + HTTP-200 expectation, and the address
   existing nowhere outside the manifest.

## Acceptance criteria

- [x] Manifest exists with exactly one egress rule, one `/32` `ipBlock` peer
      (the llama server host), one ports entry (TCP/8080), a `podSelector`
      identical to `agent-egress-strict`, and the sibling labels/namespace
- [x] `make test-kubeopencode-netpol` green (27 tests: the T9 scope guards
      plus the live-harness guards)
- [x] `make verify-llama-egress` exists as the repeatable pre-merge
      verification method: ONE agent-labeled probe must get HTTP 200 from
      the provider's OpenAI-compatible `/v1/models`; probe target extracted
      from the committed manifest at runtime (never hardcoded, `LLAMA_TARGET`
      override for portability); full `verify-kubeopencode-netpol` semantics
      unchanged; registered in the make-target audit (BITB-220) with its
      recipe pinned by `MiscTargetTests.test_k8s_script_targets`
- [x] README and security doc enumerate the policy, its scope, and its place
      in the apply order (before `networkpolicy-default-deny.yaml`), plus the
      pre-merge runbook (*Testing an egress-policy change BEFORE merging*)
      with the one-line rollback; a reader with none of the authoring
      session's context can find, apply, and test it
- [ ] (Owner step, pre-merge) On a workstation with kubeconfig: apply the
      new manifest from the PR branch, run `make verify-llama-egress`, and
      merge on PASS (runbook below)
- [ ] (Owner step, post-merge / in-pod) the connectivity probe and the
      opencode end-to-end check below

## Owner steps (unticked)

Pre-merge, from a workstation with kubeconfig (full runbook:
`k8s/kubeopencode/README.md` → *Testing an egress-policy change BEFORE
merging*):

```bash
git fetch origin && git checkout origin/feature/netpol-llama-egress
kubectl apply -f k8s/kubeopencode/networkpolicy-allow-llama-egress.yaml
make verify-llama-egress        # focused live check: agent probe -> /v1/models, expects HTTP 200
# PASS -> merge the PR. FAIL -> the cluster is still pre-PR except this one
# object; roll it back and report:
#   kubectl -n kubeopencode-system delete networkpolicy agent-egress-llama
```

Post-merge full apply, from `k8s/kubeopencode/` (the tier policies are
already live, so this is a no-op except the new file):

```bash
kubectl apply -f networkpolicy-egress-strict.yaml
kubectl apply -f networkpolicy-egress-server.yaml
kubectl apply -f networkpolicy-allow-server-ingress.yaml
kubectl apply -f networkpolicy-allow-llama-egress.yaml
kubectl apply -f networkpolicy-default-deny.yaml
```

In-pod spot check — the llama server address is read from the live
opencode config, never hardcoded here:

```bash
LLAMA_IP=$(jq -r '.provider."llama-cpp".options.baseURL' /workspace/opencode.json | cut -d/ -f3 | cut -d: -f1)
POD=$(kubectl -n kubeopencode-system get pod -l app.kubernetes.io/managed-by=kubeopencode \
  -o jsonpath='{.items[0].metadata.name}')
kubectl -n kubeopencode-system exec "$POD" -- \
  curl -s -o /dev/null -w '%{http_code}\n' -m 5 "http://${LLAMA_IP}:8080/v1/models"   # expect 200
```

Then the opencode end-to-end probe with the provider's model:

```bash
opencode run --model llama-cpp/gemma-4-26b "Reply with the single word: ping"
```

## Out of scope

- Any other LAN host or port; per-domain egress filtering (Cilium `toFQDNs` or
  an egress proxy) — the security doc's noted future migration
- Changing `agent-egress-strict` or the partition policies
- Wiring `llama-cpp` into agent fallback chains (an opencode config change,
  governed by the BITB-280 live-config gate — file separately if wanted)

## References

- `docs/SECURITY-KUBEOPENCODE.md` → *LAN opt-in* (the pattern this realizes)
- BITB-152 (strict tier), BITB-285 (`k8s/kubeopencode/` is the canonical home)
- `scripts/test_kubeopencode_netpol.py` (regression classes T1–T9)
