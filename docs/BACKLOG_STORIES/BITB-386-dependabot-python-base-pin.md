---
id: BITB-386
status: in-review
priority: P3
kind: chore
size: XS
created: 2026-12-07
prs: [1380]
---

# BITB-386: Keep the API Docker Python Base on 3.14 Until lingua Supports 3.15

## Problem

Dependabot PR #1365 (`python` 3.14-slim to 3.15-slim in `/api`) cannot pass CI. Backend API
Tests, Alembic Migration Check, Search-Eval Golden Set Validate and OpenAPI artifact freshness
fail because `lingua-language-detector==2.2.0` (`api/requirements.txt`) publishes wheels only
for cp312, cp313 and cp314 and has no sdist, so `pip install` on Python 3.15 fails with
"No matching distribution found". The project runs on 3.14 (`.python-version`). Upstream must
ship 3.15 wheels; the PR cannot fix this itself.

## Change

`.github/dependabot.yml`: the docker entry for `/api` ignores `python` minor and major updates
(patch updates continue). `scripts/Dockerfile.cost-collector` (3.12) is not covered by any
Dependabot entry, so it needs no rule.

## Acceptance criteria

- [x] Dependabot ignores `python` semver-minor/major in `/api`; patch updates still flow.
- [ ] Remove the Dependabot ignore once lingua-language-detector publishes Python 3.15 wheels,
  then bump the base image and `.python-version` together.
- [ ] Owner step: close #1365 after merge; Dependabot will not reopen it once the ignore is on `main`.
