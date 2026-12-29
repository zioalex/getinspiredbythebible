---
id: BITB-539
status: in-progress
priority: P1
kind: feature
milestone: R3
size: M
created: 2026-12-29
prs: [1558]
follow_ups: [BITB-540]
depends_on: [BITB-084, BITB-088]
---

# BITB-539: The Website Announces the iPhone and iPad App — Coming Soon Now, Live at Launch

## User Story

**As a** visitor on voxquieta.org, **I want** to learn that Vox Quieta is coming to iPhone and iPad,
and to get it from the App Store the day it is released, **so that** I can use the native app on my
device, not only on Android.

**As the** maintainer, **I want** to switch the website from "coming soon" to "available" with one
setting at launch, **so that** the announcement does not wait for a new build and review cycle on
launch day.

## Context (code read 2026-12-29)

Every app announcement on the web is Android-only today:

- `/app` (`frontend/src/app/[locale]/app/page.tsx`): title "Vox Quieta is now on Google Play", meta
  description "now on Google Play", hero image is the Play feature graphic.
- `AppInstallCta.tsx`: Google Play button for Android and desktop. iPhone visitors get the web app
  "Add to Home Screen" instructions instead (BITB-084), detected client-side with
  `isIOSUserAgent()`, which only matches iPhone/iPod (iPadOS reports a Mac user agent).
- Chat welcome card (`ChatIsland.tsx`, `Welcome.appBody`): "Now on Google Play …".
- Header `appCta` and footer `getApp` say "Get the app" and need no change.
- `PLAY_STORE_URL` lives in `frontend/src/lib/testerLinks.ts` with a `NEXT_PUBLIC_*` override.
- The site's JSON-LD is in `frontend/src/app/[locale]/layout.tsx`. It has no `MobileApplication`
  entry and no `apple-itunes-app` Smart App Banner meta.
- The iOS app has no App Store listing yet (BITB-088, BITB-531 open). Bundle `org.voxquieta.app`.

## Decisions (owner, 2026-12-29)

| Question | Decision |
|----------|----------|
| Release | Announce **"coming soon" now**. Switch to **live** at launch. |
| Switch | `NEXT_PUBLIC_APP_STORE_URL` (GitHub variable, baked at build like `NEXT_PUBLIC_DONATE_URL`). Unset = coming soon, set = live. |
| Surfaces | `/app` page and CTA, chat welcome card, Safari Smart App Banner, homepage launch banner, `MobileApplication` JSON-LD |
| Coming-soon surfaces | `/app`, welcome card **and** the homepage banner |
| Badges | Official localized store badges (Apple "Download on the App Store", Google "Get it on Google Play") |
| Web app "Add to Home Screen" path | Kept during coming soon. **Removed from `/app` when live**; people who saved it keep it. |
| Mockups | Approved 2026-12-29 (canvas "Vox Quieta website — iOS app announcement mockups"): six screens, coming soon and live. |
| Hero picture | Stays as it is in this story, although it says "web and Android"; replacing it is BITB-540. |
| Badge order in coming soon (2026-12-29, after verification) | While the App Store badge is disabled, Google Play (the working link) comes first, on iPad too. iPhone shows no Play badge. Live order unchanged. |
| Live banner button (2026-12-29, after verification) | Only iOS gets "Get it on the App Store" (App Store link). Android and desktop get "Learn more" linking to `/app`. |

## Functional Requirements

### Phase state

- FR1. One helper, `appStoreState()` in `frontend/src/lib/appLinks.ts` (moved from `testerLinks.ts`,
  which re-exports the tester links), returns `"coming-soon"` or `"live"` from
  `NEXT_PUBLIC_APP_STORE_URL`. A URL that is not `https://apps.apple.com/...` with an `id<digits>` path
  segment counts as unset (fail closed to coming soon) and logs a build-time warning.
- FR2. `appStoreId()` extracts the numeric ID from that URL for the Smart App Banner and JSON-LD.
  No second variable.

### `/app` page

- FR3. Coming soon: title "Vox Quieta is on Google Play — iPhone and iPad coming soon"; the CTA shows
  the Google Play badge plus an App Store badge rendered **disabled** (greyscale, not a link,
  `aria-disabled`) with "Coming soon to iPhone and iPad". iPhone visitors still see the "Add to Home
  Screen" instructions as the way to use it now.
- FR4. Live: title "Vox Quieta is now on iPhone, iPad and Android"; both badges are links. Order by
  platform: iPhone/iPad visitors see App Store first, Android and desktop see Google Play first
  (desktop keeps today's layout). The "Add to Home Screen" instructions are removed. While coming
  soon, Google Play comes first everywhere it shows, because the App Store badge is disabled.
- FR5. iPad detection: extend detection to iPadOS (`Macintosh` user agent **and**
  `navigator.maxTouchPoints > 1`) for the badge order only. The existing `isIOSUserAgent()` and its
  BITB-084 meaning stay unchanged.
- FR6. Meta title and description, and the story text that says "phone", name both platforms in each
  phase. The hero image (Play feature graphic) stays; a store-neutral hero is out of scope.

### Chat welcome card

- FR7. `Welcome.appBody`: coming soon "On Google Play now, coming soon to iPhone and iPad — …";
  live "Now on the App Store and Google Play — …". Still links to `/app`.

### Homepage launch banner

- FR8. New `AppLaunchBanner` (styled like `ChurchFinderBanner`) above the chat welcome: coming soon
  "Coming soon to iPhone and iPad" with a "Learn more" link to `/app`; live "New: Vox Quieta for
  iPhone and iPad" with an App Store link on iOS, and "Learn more" linking to `/app` on Android and
  desktop.
- FR9. Dismissible. The dismissal is stored in `localStorage` per phase (`appLaunchBanner:coming-soon`,
  `appLaunchBanner:live`), so a visitor who dismissed "coming soon" still sees the launch message once.
- FR10. The live banner stops showing after `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL` (ISO date). With
  no date set it keeps showing (see Open Questions).
- FR11. The banner shows on the homepage for every visitor, including the saved web app. The native
  Android and iOS apps do not load the website homepage, so they never show it.

### Smart App Banner and structured data (live phase only)

- FR12. Live: `<meta name="apple-itunes-app" content="app-id=<id>">` in the `[locale]` layout head,
  so Safari on iPhone/iPad shows its native Get/Open banner. Absent in coming soon.
- FR13. JSON-LD: add a `MobileApplication` node for Android (now) and one for iOS (live only), with
  `name`, `operatingSystem`, `applicationCategory: "LifestyleApplication"`, `offers` (price 0, `priceCurrency: "USD"`),
  `installUrl`/`url`. No ratings (we have none to cite).

### Badges

- FR14. Official badge artwork, localized for the 11 locales where Apple and Google publish one,
  English fallback otherwise, in `frontend/public/badges/app-store/<locale>.svg` and
  `frontend/public/badges/google-play/<locale>.png`. Apple publishes no Arabic or Hindi badge
  (English fallback); the Portuguese Apple badge is European Portuguese (pt-PT).
  Sizes and clear space follow each store's guidelines (App Store badge minimum 40 px high on screen;
  both badges the same height). `alt` text is the badge's own words in the page language.
- FR15. The badge artwork is used unmodified. A disabled App Store badge in coming soon is the
  official artwork at reduced opacity/greyscale, with a visible "Coming soon" label next to it, never
  text baked into the artwork.

## Non-Functional Requirements

- **Languages:** every new string in all 11 `frontend/messages/*.json` (en, it, de, es, fr, pt, ar,
  ru, zh, hi, ko); CI translation checks stay green. Arabic RTL layout of the badge row and banner.
- **Static rendering:** `/app` and the homepage stay statically generated; the phase is decided at
  build time, the platform order client-side after hydration (same pattern as `AppInstallCta`).
  No hydration mismatch: first render = desktop order.
- **Accessibility:** banner dismiss button has an accessible name; disabled badge is not focusable
  and its "coming soon" label is read by screen readers; colour contrast AA.
- **Performance:** App Store badges are SVG and Google Play badges PNG, sized with `width`/`height` to avoid layout shift; no new JS
  dependency.
- **SEO:** no change to `/app` canonical or hreflang; JSON-LD validates in Google's Rich Results
  schema rules.
- **Android and iOS apps:** no change.

## Acceptance Criteria

- [ ] `appStoreState()`/`appStoreId()` unit tests: unset, valid, malformed and non-Apple URLs.
- [ ] `/app` renders the coming-soon title, disabled App Store badge and the web app instructions on
      iPhone when the URL is unset (Vitest, per locale for the title key).
- [ ] `/app` renders the live title and both badge links, App Store first on iPhone and on iPad
      (`maxTouchPoints` mocked), Play first on Android, no "Add to Home Screen" text (Vitest).
- [ ] Welcome card text matches the phase.
- [ ] `AppLaunchBanner`: shows per phase, dismissal stored per phase, a coming-soon dismissal does
      not hide the live banner, hidden after `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL` (Vitest with fake
      timers).
- [ ] `apple-itunes-app` meta and iOS `MobileApplication` JSON-LD are present only when live; the
      Android node is always present (layout test).
- [ ] All 11 locale files have the new keys (existing i18n test); Arabic renders RTL (snapshot or
      `dir` assertion).
- [ ] Badge assets exist for every locale or fall back to English (test over `routing.locales`).
- [ ] `NEXT_PUBLIC_APP_STORE_URL` and `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL` are in
      `scripts/env-manifest.yaml`, the frontend `Dockerfile` build args and `azure-deploy.yml`
      (`vars.*`), and documented in `docs/LOCAL_DEVELOPMENT.md` / `docs/RELEASE_PROCESS.md`.
- [ ] Owner step: at iOS launch (after App Review approves BITB-088), set the GitHub variable
      `NEXT_PUBLIC_APP_STORE_URL` to the App Store link and `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL` to
      the banner end date, then run **Actions > Build and Deploy to Azure > Run workflow** on `main`
      with `action: deploy`, `deploy_component: frontend`, `skip_build` unticked, and start a new
      frontend revision if that commit was already deployed (`docs/RELEASE_PROCESS.md`, "iOS launch
      day").
- [ ] Owner step: confirm the localized badge files may be used as downloaded (Apple Marketing
      Resources and Google Play badge generator terms).

## Out of Scope

- A store-neutral `/app` hero image (the Play feature graphic stays).
- Universal links / `apple-app-site-association` (opening voxquieta.org links in the app).
- A Play Store "Smart Banner" equivalent for Android (Chrome has none built in).
- Changes to the Android or iOS apps, or the What's New release notes (a release-notes entry for the
  iOS launch belongs to BITB-088's release).
- Renaming `testerLinks.ts` consumers beyond the re-export.

## Follow-ups

- BITB-540: the `/app` hero picture says "11 languages · web and Android".

## Open Questions

1. Banner end: a fixed date variable (planned) or an automatic N days after launch? The plan uses the
   date variable; no date set = banner shows until the variable is set or the code is removed.
2. Milestone: set to R3 with BITB-531 (the 1.0.0 submission). Move if the launch is in another train.

## Plan

### Files

| File | Change |
|------|--------|
| `frontend/src/lib/appLinks.ts` (new) | `PLAY_STORE_URL`, `appStoreUrl()`, `appStoreState()`, `appStoreId()`, `launchBannerUntil()` |
| `frontend/src/lib/testerLinks.ts` | Keep tester links; re-export `PLAY_STORE_URL` from `appLinks` so existing imports keep working |
| `frontend/src/lib/platformDetection.ts` | Add `detectMobilePlatform(ua, maxTouchPoints): "ios" \| "android" \| "desktop"`; leave `isIOSUserAgent` as is |
| `frontend/src/components/StoreBadges.tsx` (new) | Renders the two badges for a locale, phase and platform order; disabled App Store badge in coming soon |
| `frontend/src/components/AppInstallCta.tsx` | Use `StoreBadges`; keep the iPhone web app instructions only in coming soon |
| `frontend/src/app/[locale]/app/page.tsx` | Pass phase + locale; phase-specific title/meta keys |
| `frontend/src/components/AppLaunchBanner.tsx` (new) | Dismissible banner, per-phase `localStorage` key, end date |
| `frontend/src/app/[locale]/ChatIsland.tsx` | Mount the banner above the welcome; phase-specific `Welcome.appBody` key |
| `frontend/src/app/[locale]/layout.tsx` | `apple-itunes-app` meta and `MobileApplication` nodes in the existing JSON-LD |
| `frontend/messages/*.json` (11) | New keys: `App.titleComingSoon/titleLive`, `metaDescription*`, `iosComingSoon`, `Welcome.appBodyComingSoon/appBodyLive`, `AppLaunchBanner.*`, badge alt texts |
| `frontend/public/badges/**` | Official localized badges: App Store SVG, Google Play PNG (22 files at most) |
| `frontend/Dockerfile`, `.github/workflows/azure-deploy.yml`, `scripts/env-manifest.yaml` | Two new `NEXT_PUBLIC_*` build args from `vars.*`, like `NEXT_PUBLIC_DONATE_URL` |
| `docs/RELEASE_PROCESS.md` | "iOS launch day" step: set the variables, redeploy, check the page |
| Tests | `appLinks.test.ts`, `platformDetection.test.ts`, `StoreBadges.test.tsx`, `AppLaunchBanner.test.tsx`, updated `AppInstallCta.test.tsx`, `app/page.test.tsx`, `page.test.tsx`, layout JSON-LD test |

### Verification

- `cd frontend && npx vitest run && npm run lint && npx tsc --noEmit && npm run build`, built twice:
  without the URL (coming soon) and with a sample `https://apps.apple.com/app/vox-quieta/id1234567890`
  (live), checking the generated `/en/app` and `/ar/app` HTML for the expected title, meta and
  JSON-LD.
- Screenshots of `/app` and the homepage in both phases, en + ar, iPhone and desktop viewports.
- `make backlog-check`.
