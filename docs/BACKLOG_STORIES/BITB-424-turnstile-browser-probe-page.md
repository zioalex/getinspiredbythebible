---
id: BITB-424
status: in-review
priority: P2
kind: chore
size: S
created: 2026-12-16
depends_on: [BITB-085]
prs: [1433]
---

# BITB-424: Browser Probe Page for Turnstile Behaviour on iPhone

## User story

As the owner without a Mac, I want a page on the production site that runs the Turnstile checks of
the BITB-085 probe in Safari and in an in-app browser on my iPhone, so I get early evidence before
anyone builds the native app.

## Why

The native probe (`tools/ios-probe/`) needs Xcode and a Mac. Turnstile site keys are origin-bound, so
the check must be served from the site's own domain. Static files in `frontend/public` are served as-is.

## Spec

- `frontend/public/ios-probe/` holds `turnstile-probe.html`, `turnstile-probe.js` and
  `probe-core.js` (dependency-injected state machine mirroring the Android interceptor).
- Checks (a) token and POST (422 expected, an empty body passes Turnstile and then fails validation,
  so no model call and nothing stored), (b) single-use (403), (c) forced 403 then exactly one retry
  (422), (d) suppressed token: 5s and 8s waits, fail-open without a token, no hang; plus "Run all".
- Environment panel, timestamped log, "Copy log" and "Copy result JSON" (no tokens).
- `noindex`, disallowed in `robots.txt`, not in the sitemap, no analytics, no token storage.
- Documented in `docs/ios/turnstile-wkwebview-probe.md`.

## Acceptance criteria

- [x] Core state machine, page, and vitest coverage (fake clock, no real timers).
- [x] robots disallow rule with a test; page absent from the sitemap.
- [x] Docs section and pointer from `tools/ios-probe/README.md`.
- [ ] Owner step: after merge and deploy, open the page on the iPhone in Safari and in an in-app
      browser, run all tests, paste the result JSON into the doc's result log.
- [ ] Owner step: remove the page (and its robots rule and tests) when BITB-085 closes, or record a
      decision to keep it.

## Out of scope

It does not replace the WKWebView gate of BITB-085 and does not satisfy it.
