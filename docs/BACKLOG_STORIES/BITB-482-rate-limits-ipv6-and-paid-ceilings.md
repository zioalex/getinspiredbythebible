---
id: BITB-482
status: done
priority: P1
kind: nfr
milestone: R3
size: M
created: 2026-12-25
prs: [1501, 1525]
---

# BITB-482: Per-IP Limits Hold for IPv6, and Paid Endpoints Have a Total Ceiling

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

`api/utils/client_ip.py` returns the full address and the limiter counts each one separately. That
suits IPv4, but an IPv6 connection normally owns a whole /64 network, so a per-address count does not
limit one visitor. Nothing limits the total use of the endpoints that can cost money without a
Turnstile check (`/scripture/search`, `/chat/finalize`).

## Requirements

1. IPv6 callers are counted per /64 network in every limiter. IPv4, including IPv4-mapped IPv6
   addresses, stays per address.
2. The full address is still used where it matters: Turnstile `remoteip` and the local-only gate.
3. A total per-minute ceiling for paid calls from endpoints without Turnstile, across replicas, with
   a metric and an alert. When it is reached, search falls back to text search and finalize skips its
   LLM call; neither returns an error.

## Acceptance criteria

- [x] Addresses in one /64 share a limit; two different /64s do not (tests for chat and every scope).
- [x] IPv4 and IPv4-mapped addresses behave as today.
- [x] Reaching the ceiling degrades as described, in all 11 languages.
- [x] `docs/SECURITY.md` describes both rules (the limits table itself is BITB-347).
- [x] Owner step: confirm the ceiling (`rate_limit_open_paid_per_minute`, shipped as 60) and set a
      spending limit on the OpenRouter key. Done 2026-12-26: the owner set the spending limit and read
      `RATE_LIMIT_OPEN_PAID_PER_MINUTE` = 60 on the deployed backend.

## Decisions

- One ceiling for both endpoints, counted in the shared store. A finalize request counts only when it
  needs an LLM call; monitor probes do not count.
- While the store keeps failing the paid calls are skipped: an uncounted call has no upper limit. The
  first few failures are counted per replica in memory, like every other limit.
- Finalize releases its database connection before the check, so many finalize requests at once
  cannot use up the connection pool.
- The text search fallback needs every word to match, so long questions, and Chinese text without
  spaces, often find nothing. Accepted: no screen in the web, Android or iOS app uses
  `/scripture/search` today. Revisit this if one starts to.

## Related

BITB-297, BITB-298, BITB-308, BITB-320, BITB-345, BITB-347
