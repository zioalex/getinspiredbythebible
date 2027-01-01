---
id: BITB-485
status: in-progress
priority: P2
kind: nfr
milestone: R3
size: M
created: 2026-12-25
prs: [1533]
follow_ups: [BITB-525]
---

# BITB-485: Browser Security Headers, and Safe Handling of Outside Content in Clients

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

- The web app sets no Content-Security-Policy, `frame-ancestors`, HSTS or `nosniff`. Cloudflare may
  add some; the live responses were not checked.
- The 2026-12 audit (PR 1497) reports that a Markdown image in an answer loads from any outside address (O20).
- Android opens a church's website link without checking that it is a web address
  (`ChurchFinderBottomSheet.kt`). iOS already accepts only web addresses (`ChurchLinks.websiteURL`).

## Requirements

1. Response headers on every web page: CSP, `frame-ancestors 'none'`, HSTS, `nosniff` and a referrer
   policy. CSP starts in report-only mode and must allow Turnstile, the API and read-aloud.
2. Answers never load outside images, on web, Android and iOS.
3. Android opens only `http` and `https` church links, with the same rules and test cases as iOS.

## Acceptance criteria

- [x] A test checks the headers on localized pages, including Arabic (right to left), and the 404 page.
- [x] Chat, Turnstile, share image and read-aloud work with CSP enforced.
- [x] Tests on all three clients for images in answers.
- [x] Android link tests match the iOS cases.
- [ ] Owner step: compare the live headers before and after.

## Notes

- The full policy ships report-only. CI builds with `CSP_ENFORCE=true`, so chat, a stubbed Turnstile
  and read-aloud run under the enforced policy. The real Turnstile was not tested. The share image
  (`/og/*.png`) is loaded by other sites, so this policy does not affect it.
- `script-src` needs `'unsafe-inline'`: the pages are static, so there are no per-request nonces.
- The Android wiring test reads the source; it does not observe a network request from the chat.

## Follow-ups

- BITB-525: enforce the policy in production and raise the HSTS duration.
