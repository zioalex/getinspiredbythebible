---
id: BITB-525
status: todo
priority: P2
kind: nfr
milestone: R3
size: S
created: 2026-12-28
depends_on: [BITB-485]
---

# BITB-525: Enforce the Content-Security-Policy in Production and Raise the HSTS Duration

**Follow-up of:** BITB-485.

## Problem

BITB-485 sends the full policy as `Content-Security-Policy-Report-Only`, so in production it blocks
nothing. No report endpoint is configured, so violations appear only in each visitor's browser
console. `Strict-Transport-Security` starts at one day (`frontend/securityHeaders.js`).

Cloudflare may add its own scripts to the live pages (for example its analytics beacon). The policy
does not allow them, and this could not be checked from the repo.

## Requirements

1. Find out what the policy would block on the live site, before enforcing.
2. Pass `CSP_ENFORCE=true` as a frontend build arg in `azure-deploy.yml`.
3. Raise the HSTS duration to one year once HTTPS has been stable under the short value.

## Acceptance criteria

- [ ] Owner step: open the live home page, a chat with Turnstile and an Arabic page, and list any
      "Content Security Policy" messages from the browser console here.
- [ ] Hosts that are really needed are added to the policy, with a test.
- [ ] Production sends the full policy as `Content-Security-Policy`, with a test on the workflow.
- [ ] HSTS is one year.
