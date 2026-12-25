---
id: BITB-485
status: todo
priority: P2
kind: nfr
milestone: R3
size: M
created: 2026-12-25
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

- [ ] A test checks the headers on localized pages, including Arabic (right to left), and the 404 page.
- [ ] Chat, Turnstile, share image and read-aloud work with CSP enforced.
- [ ] Tests on all three clients for images in answers.
- [ ] Android link tests match the iOS cases.
- [ ] Owner step: compare the live headers before and after.
