---
id: BITB-464
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-22
---

# BITB-464: Get told when an agent is down or the pull token is about to expire

The agents showed unhealthy from 2026-12-17 and nothing said so (BITB-461). The first blocker
found was an expired `ghcr-pull` token.

## Acceptance criteria

- [ ] An agent not Ready for 15 minutes notifies the owner
- [ ] The `ghcr-pull` token's expiry is warned about at least a week ahead
