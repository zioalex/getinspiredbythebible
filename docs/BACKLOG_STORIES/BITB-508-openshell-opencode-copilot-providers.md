---
id: BITB-508
status: in-review
priority: P2
kind: chore
size: XS
created: 2026-12-26
prs: [1521, 1530]
depends_on: [BITB-466]
---

# BITB-508: OpenShell provider profiles for OpenCode Zen and GitHub Copilot

## Story

As the owner, I want the sandbox to be able to reach OpenCode's hosted models and GitHub Copilot,
so that choosing those models in OpenCode does not fail with `ECONNREFUSED`.

Observed 2026-12-26: "Iceman Free" in the sandbox failed with
`NET:REFUSE [MED] DENIED models.opencode.ai [reason:policy_dns_ineligible]`; only `openrouter.ai`
was open.

## Acceptance criteria

- [x] `k8s/openshell/providers/opencode.yaml` opens `opencode.ai` and `models.opencode.ai`.
- [x] `k8s/openshell/providers/github-copilot.yaml` opens the Copilot hosts and one `api.github.com` path.
- [x] `opencode.sh` attaches either provider to a new sandbox when the gateway has it.
- [x] README section and `scripts/test_openshell_providers.py`.
- [ ] Owner step: import both profiles, create both providers on the gateway with a key each.
- [ ] Owner step: run one OpenCode Zen model and one Copilot model in the sandbox; add any host
  the log still refuses (the Copilot hosts and token variable are not proven live).
- [ ] Owner step: confirm that opencode in the sandbox reads the Copilot token from
  `GITHUB_COPILOT_TOKEN`; if it only reads its own `auth.json`, the provider needs another design.
  Observed 2026-12-27: a classic token gets 404 from `/copilot_internal/v2/token`, and
  `opencode auth login` inside the sandbox fails with `ECONNREFUSED` (device login is not allowed).
