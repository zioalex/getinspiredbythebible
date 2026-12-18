# Turnstile in WKWebView — Required Feasibility Probe (BITB-085)

**Status:** REQUIRED, NOT YET EXECUTED in a native-app `WKWebView`. The browser probe page has been
run once in Mobile Safari on a physical iPhone (2026-12-17, all four tests PASS, see the result log),
which is not the gate.
**Owner:** Maintainer. **Target date:** 2026-09-12. **Blocks:** BITB-085 closure and BITB-087 start.
**Why:** every POST (chat, chat/stream, church/search, feedback, contact) requires `X-Turnstile-Token`. Android proves the machine in `android/app/src/main/kotlin/org/voxquieta/app/data/remote/interceptors/TurnstileInterceptor.kt` (POST-only, single-use consumed on every attached request, 403 → `requestReset()` → exactly one retry, 5s first wait / 8s retry, fail-open). iOS must reproduce it in a `WKWebView` hosting the Cloudflare widget (Android parallel: `.../presentation/components/TurnstileWebView.kt` + `security/TurnstileManager.kt`).

## Required execution

The browser probe page below runs without Xcode, but it only exercises Safari or an in-app browser.
The steps in this section remain an execution requirement: the BITB-085 gate is closed only by a
result from the widget inside a native-app `WKWebView` on a physical iPhone.

1. Create a minimal iOS 17+ Xcode app containing a `WKWebView`, local HTML that renders Cloudflare's
   widget, a `WKScriptMessageHandler` token bridge, and a `URLSession` POST path.
2. On a physical iPhone, fresh-install the app and obtain the production site key from `https://api.voxquieta.org/config`
   (the backend host — `voxquieta.org/config` is the frontend and returns a 307 to `/en/config`).
3. Obtain an actual token and verify that a POST carries it as `X-Turnstile-Token`.
4. Verify that the attached token is consumed after one request and is not reused.
5. Force a 403 with a stale token; verify widget reset, a fresh token, and exactly one retry.
6. Suppress token delivery; verify 5-second initial and 8-second retry waits fail open without a hang.
7. Commit the runnable probe or an immutable artifact link, then record the observations below.

Reading Cloudflare or WebKit documentation does not satisfy this gate. Simulator-only results do not
satisfy it. Do not mark native SwiftUI committed until every pass criterion has observed evidence.

Full Android reference: `TurnstileInterceptor.kt:26-80` (single-use consume + 403-retry-once + fail-open), `TurnstileManager.kt` (token/reset/error flows), `TurnstileWebView.kt` (hidden WebView + `window.resetWidget()` + reload-with-backoff recovery).

### Preliminary observation (2026-10-30)

The maintainer verified **today** that the production Turnstile widget renders, solves,
and its POSTs succeed end-to-end in **mobile Safari on their physical iPhone** (device
model / iOS version TBD by maintainer). This is a **de-risking observation only — it
does NOT satisfy this gate**: the gate specifically requires the widget running inside
a `WKWebView` embedded in a native iOS app on a physical device. The in-app WKWebView
probe below remains **REQUIRED and UNRUN**. A runnable probe package now exists at
`tools/ios-probe/` (see its README) so the probe is pure execution on the maintainer's
first Mac session; reading this observation does not replace running it.

## Browser probe page (no Xcode needed)

BITB-424 adds a static page that runs the same four checks (a to d) in any browser or in-app
WebView, for an owner without a Mac. It lives in `frontend/public/ios-probe/` and is served from the
production frontend origin (Turnstile site keys are origin-bound), at the path
`/ios-probe/turnstile-probe.html` on the production site. It is `noindex`, disallowed in
`robots.txt` and absent from the sitemap, and it stores no tokens.

**What a pass proves:** Turnstile renders and issues tokens in that browser, the API accepts a token
sent as `X-Turnstile-Token` (a 422 means the token passed and only the deliberately empty body was
rejected: no model call, nothing stored), a token is single-use (re-sent token gives 403), a forced
403 resets the widget and retries exactly once, and a suppressed token fails open after the 5s and
8s waits without hanging.

**What it does not prove:** the BITB-085 gate. That gate needs the widget inside a `WKWebView` in a
native app on a physical device. This page is an early check and de-risking evidence only; it does
not tick the result log below.

How to run it:

1. On the iPhone, open the page in Safari. Wait for the Environment panel to show "Turnstile script
   loaded" and the widget state to reach "token ready".
2. Tap "Run all" (about 20 to 40s plus network: (d) alone takes about 13 to 15s, and (b), (c) may wait
   for the widget to issue a fresh token) or the buttons (a) to (d) in order. (b) needs (a) to have
   passed; otherwise it reports INCONCLUSIVE instead of a misleading pass.
3. Read the Results table: each line is PASS or FAIL with the observed status codes
   ((a) 422, (b) 403, (c) 403 then one retry then 422, (d) 403 with no token after about 13s).
4. Tap "Copy result JSON" (and "Copy log") and paste into the notes below.
5. Repeat inside an in-app browser: paste the page address into a note, message or chat app and
   open it from there (many in-app browsers are `WKWebView`s). The Environment panel's "likely
   embedded WebView" verdict is a heuristic from the user agent, not proof; compare it between runs.
6. Open the page on the canonical host, not the `www.` one: the API address is derived by dropping
   `www.`, and the `www.` origin may not be allowed by the API's CORS rules, which would show up as
   failed requests rather than a Turnstile result.
7. The API address is derived from the page host. A `?api=` override (or a typed value) is accepted
   only for https on exactly the derived API host (`api.` plus the page host without `www.`) or the page's
   own host, on the page's port (http localhost only when the page
   itself is on localhost); anything else is rejected and no token is sent, so a crafted link cannot
   capture a solved token.

Every request is sent with `redirect: error`, so a redirect (for example a 307 to another origin) is
refused instead of followed with the token; the test then fails with a "network error, CORS block or
redirect refused" message (the browser does not say which).

Differences from Android, on purpose: the probe attaches a token only to POST (Android attaches a
cached token to any non-ungated request, GETs included) and stops the first wait early when the
widget reports an error (Android checks the error flag once, before waiting). On a 403 where the
request had already consumed (and reset) its token, the probe does not reset the widget a second
time, to avoid a burst of resets that can make Cloudflare fire its error callback; the single reset
is equivalent for the retry.

Record under "Result log" as a separate line marked "browser probe page (not the gate)": date,
device, iOS version, which browser, the JSON.

Removal: delete `frontend/public/ios-probe/`, the robots rule and its tests once BITB-085 closes,
unless it is deliberately kept as a diagnostic.

## Official vendor documentation (2026-10-30)

Researched today against Cloudflare's "Mobile implementation" page —
<https://developers.cloudflare.com/turnstile/get-started/mobile-implementation/>
(last updated 2026-05-05, fetched 2026-10-30):

- Turnstile does **not** run natively in mobile apps. Cloudflare's documented pattern for native
  iOS apps is exactly ours — a WebView inside the app hosting a page with the widget — and
  Cloudflare ships an iOS WKWebView (Swift) example implementing it.
- Cloudflare's stated WebView requirements, and how the runnable probe (`tools/ios-probe/`,
  PR #1235) meets each: **JavaScript enabled** and **DOM storage** — WKWebView defaults, untouched
  in the probe; **access to `challenges.cloudflare.com`**, including `about:blank`/`about:srcdoc`
  connections — the probe applies no URL filtering; **consistent User Agent across the session** —
  a mid-session UA change fails the challenge, and the probe sets no `customUserAgent`, so the
  default UA stays stable; **CSP must not block Cloudflare domains** — the probe's widget page
  ships no restrictive CSP; **cookie/localStorage persistence** — the probe uses the default
  `WKWebsiteDataStore` and loads the widget page with the production domain
  `https://voxquieta.org` as `baseURL`.
- **Conclusion:** vendor documentation supports the WKWebView pattern — strengthening the
  provisional Option C recommendation in `docs/ios/delivery-approach.md` — but it does **not**
  satisfy this gate. As stated above, reading documentation does not count: the observed
  physical-device probe run remains **REQUIRED and UNRUN**.

## Result log (observations only)

- **2026-12-17 — browser probe page (not the gate).** iPhone, iOS 18.7, Mobile Safari (not an
  embedded web view, `likelyEmbeddedWebView: false`), production site, real Cloudflare widget and
  real API. Widget reached "token ready"; (a) 422 with 0 retries, (b) re-sent token 403,
  (c) 403 then 1 retry then 422, (d) no token: 403, sent without token, 1 retry, 13.3 s, no hang.
  The in-app browser run was not done (owner could not run it). Observed with the page from
  PR #1433. This shows the token state machine works on WebKit; it says nothing about a
  native-app `WKWebView`, so the entry below stays open.

  ```json
  {
    "date": "2026-12-17T21:05:43.243Z",
    "userAgent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.2 Mobile/15E148 Safari/604.1",
    "origin": "https://voxquieta.org",
    "isSecureContext": true,
    "likelyEmbeddedWebView": false,
    "scriptLoaded": true,
    "widgetState": "token ready",
    "tests": {
      "a": {"outcome": "PASS", "status": 422, "retries": 0},
      "b": {"outcome": "PASS", "status": 403},
      "c": {"outcome": "PASS", "firstStatus": 403, "retries": 1, "status": 422},
      "d": {"outcome": "PASS", "status": 403, "retries": 1, "elapsedSeconds": 13.3}
    }
  }
  ```

  The JSON above drops the per-test `detail` strings and null fields of the page's output.

- [ ] **UNRUN** — no observed result. Record date, device model, iOS version, site-key environment,
      token obtained (yes/no), single-use behavior, 403 retry count, timeout behavior, and artifact
      commit/link. A failure disqualifies option C until resolved.
