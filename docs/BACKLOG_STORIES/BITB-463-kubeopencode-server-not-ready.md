---
id: BITB-463
status: cancelled
priority: P3
kind: chore
size: S
created: 2026-12-22
---

# BITB-463: kubeopencode-server fails its readiness check

**Cancelled (2026-12-26):** KubeOpenCode is no longer used (archived upstream 2026-12-01; owner stopped all KubeOpenCode activity). Closed without completing the remaining work; removal of the deployment is tracked in BITB-489.

Observed 2026-12-22: the `kubeopencode-server` pod was `0/1 Running`; `GET /ready` (port 2746)
returned 503 while `/health` returned 200. The response body and server log did not say why.
The agents run without it.

## Acceptance criteria

- [ ] Failing dependency identified
- [ ] Pod Ready, or the reason it cannot be is documented
