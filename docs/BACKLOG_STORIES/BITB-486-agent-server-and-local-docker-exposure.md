---
id: BITB-486
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-25
---

# BITB-486: Agent Server Needs a Password, and Local Docker Listens Only Locally

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

- `k8s/kubeopencode/agent-default-wf2.yaml` sets no server password (a deliberate choice in BITB-172),
  and the ingress NetworkPolicy admits more than the clients that need it. The agent holds GitHub and
  model provider credentials. Whether the live cluster adds a password was not checked.
- `docker-compose.yml`, `docker-compose.local-prod.yml` and `docker-compose.local-prod-acr-be.yml`
  publish ports on every network interface. The `local-prod` files run against the production database.

## Requirements

1. The agent server requires a password from a Secret, and mobile access keeps working.
2. The NetworkPolicy admits only the named clients.
3. Compose files bind to `127.0.0.1` by default; other interfaces need an explicit override file.

## Acceptance criteria

- [ ] A manifest test fails if the password or the narrow policy is removed.
- [ ] A test fails if a default compose file publishes a port on every interface.
- [ ] `k8s/kubeopencode/README.md`, `mobile-access.md` and `docs/LOCAL_DEVELOPMENT.md` are updated.
- [ ] Owner step: create the Secret, apply the manifests, confirm phone access.

## Related

BITB-172, BITB-466
