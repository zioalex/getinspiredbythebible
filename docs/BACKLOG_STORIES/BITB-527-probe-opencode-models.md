---
id: BITB-527
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-28
depends_on: [BITB-526]
---

# BITB-527: Notice when an OpenCode fallback model stops answering

## Problem

`model-existence-probe.yml` runs `scripts/check_configured_models.py`, which reads the app's models only
(`api/`, `deployment/variables.tf`) and checks that OpenRouter lists them. It does not read
`opencode.json`, and a listed model whose provider answers 404 passes. So the failure of
`nvidia/nemotron-3-ultra-550b-a55b:free` (BITB-526) was found by a person.

## Acceptance criteria

- [ ] The probe covers every `openrouter/` model in `opencode.json`.
- [ ] A free model that is listed but does not answer is reported (one minimal request per model, or
      OpenRouter's endpoint status; decide by cost and need for a key).
- [ ] `nvidia/nemotron-3-ultra-550b-a55b:free` is checked again; if it still returns 404 it is replaced.
