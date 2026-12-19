---
id: BITB-418
status: todo
priority: P2
kind: nfr
milestone: R3
size: S
created: 2026-12-13
depends_on: [BITB-294, BITB-353]
---

# BITB-418: Switch On Azure Content Safety in Production as the Third Moderation Hop

## User story

As the owner, I want Azure AI Content Safety live behind Llama Guard and OpenAI Moderation, so that
a chat message is still moderated by a classifier when both of those are down.

## Problem

BITB-294 (#1323) built the Azure resource and wired the `openai_moderation,azure` failover chain,
but shipped it switched off (`enable_azure_content_safety = false` in
`deployment/terraform.tfvars`). BITB-353 (#1373) added the privacy-policy disclosure it needed.
Nothing has been measured or switched on yet. Split out of BITB-294 on 2026-12-13 so R1 could
ship: the OpenAI failover alone passed its golden-set gate (BITB-288, run 48662242762).

## Acceptance criteria

- [ ] Owner step: choose the SKU (`azure_content_safety_sku`: F0 free, only one per subscription,
      or S0 paid).
- [ ] Owner step: confirm Azure Content Safety is available in northeurope, else set
      `azure_content_safety_location`.
- [ ] Owner step: run the *Safety Golden Set* workflow with `classifier=azure` against the
      provisioned resource; record the tables here, especially self-harm-only → help-seeking
      (BITB-292 D1). Enable only if it meets the failover gate (BITB-395).
- [ ] Set `enable_azure_content_safety = true` and the production chain
      `openai_moderation,azure` in `deployment/terraform.tfvars` (PR), then the owner runs
      `terraform apply`.
- [ ] Production startup log shows no "azure ... incomplete" warning.
- [ ] One forced double-outage request takes the Azure hop (`failover_total{to_stage="azure"}`).

## Related

BITB-294, BITB-353, BITB-288, BITB-292, BITB-354, BITB-395.
