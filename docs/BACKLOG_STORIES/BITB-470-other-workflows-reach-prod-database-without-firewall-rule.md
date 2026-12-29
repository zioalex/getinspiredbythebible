---
id: BITB-470
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-23
follow_ups: []
depends_on: [BITB-468]
---

# BITB-470: Search Eval Reaches the Production Database Without a Firewall Rule

## Problem

BITB-468 gave the deploy jobs a temporary firewall rule for runners that `AllowAzureServices` does
not admit. One other workflow connects to the database from GitHub-hosted runners and has the same
exposure:

- `.github/workflows/search-eval-full.yml`, job `eval-prod`: logs in with the `ARM_*` principal,
  looks up the server FQDN and connects as `search_eval_ro`. It can likely reuse
  `scripts/ci_db_firewall.sh` as it is. Its environment is `search-eval`.

The weekly cost evidence job had the same exposure; it was removed in BITB-529.

## Acceptance Criteria

- [ ] The workflow reaches the database from any GitHub runner, or the story records why not
- [ ] Any temporary rule is removed even when the job fails, with a test on the workflow
