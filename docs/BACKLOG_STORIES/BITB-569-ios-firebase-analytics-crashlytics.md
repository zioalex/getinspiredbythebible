---
id: BITB-569
status: todo
priority: P2
kind: feature
milestone: R3
size: L
created: 2027-01-01
prs: [1590]
---

# BITB-569: iOS Firebase Analytics and Crashlytics (Android Parity)

## User story

As the owner, I want the iOS app to report the same product events and crashes as the Android app, so that one
GA4/Crashlytics project shows engagement and stability for both platforms (BITB-137 Phase 2), without adding an
advertising-ID permission prompt or weakening the App Privacy label more than necessary.

Evaluate against Apple App Analytic. What are the main difference?

## Decisions (owner, 2027-01-01)

| Question | Decision |
| --- | --- |
| Products | Firebase Analytics **and** Crashlytics |
| IDFA / ATT | **No IDFA, no ATT prompt.** Use Firebase's IDFA-free analytics product (no AdSupport). `NSPrivacyTracking` stays `false`. |
| Consent model | **Match Android** (Stage 1 confirms what Android does and mirrors it; no new UI unless Android has it). |
| `GoogleService-Info.plist` | CI secret written at build time, git-ignored, like Android's `write-google-services` action. App builds and runs without it and falls back to NoOp. |
| Firebase iOS app registered? | **Not yet.** Registering bundle `org.voxquieta.app` and adding the secret is an owner step. The feature ships wired but inert until then. |

## Functional requirements

1. `AnalyticsProtocol` in the iOS app with a `NoOpAnalytics` default and a `FirebaseAnalyticsHelper`, mirroring
   Android's `AnalyticsHelper` / `NoOpAnalyticsHelper` / `FirebaseAnalyticsHelper` (BITB-087 "Analytics, Crash
   Reporting, and Privacy").
2. Event names and parameter names are identical to Android's constants (`AnalyticsHelper.kt`), for every event whose
   feature exists on iOS. Events for features iOS lacks are not emitted; the gap is listed in the story.
3. Screen views, non-fatal exception recording and Crashlytics breadcrumb logging behave as on Android
   (`setCurrentScreen`, `recordNonFatalException`).
4. Firebase is **disabled in debug builds** (NoOp), like Android's `FIREBASE_ENABLED=false`.
5. Firebase is also NoOp when `GoogleService-Info.plist` is absent (forks, local builds, CI without the secret): no
   crash at launch, no network call.
6. No user content is sent: no chat text, verse text, contact details, IP or user identifiers in event params
   (same data rules as Android).
7. Crashlytics dSYMs are uploaded by `ios-testflight.yml` so crashes symbolicate.
8. `PrivacyInfo.xcprivacy` declares the data Firebase collects (product interaction, crash data, performance data,
   device ID / other diagnostic data as Firebase's own manifest requires), all `Linked=false`, `Tracking=false`.
9. Privacy policy (`frontend/public/legal/privacy-policy*.md`, all 11 languages) says Firebase Analytics and
   Crashlytics are used in the Android **and iOS** apps (BITB-565 currently says Android only); the
   privacy-policy data-inventory guard (BITB-328) stays green.
10. `ios/README.md`, `docs/secrets-inventory.yaml` and the iOS sections of the docs name the new secret and the
    owner steps.

## Non-functional requirements

- Platforms: iPhone and iPad, iOS 17+. No new permission prompt (BITB-087 rule).
- All 11 languages: the privacy policy is updated in all of them; no new user-visible UI strings are expected.
- No verse regex on iOS (`scripts/check_ios_no_verse_regex.sh` stays green); the Swift package
  `VoxQuietaCore` stays Foundation-only (no Firebase import there).
- Accessibility: no UI change.
- Performance: Firebase configured once at launch, off the critical render path; NoOp has zero cost.
- Supply chain: Firebase added via Swift Package Manager in `ios/project.yml`, pinned to an exact version.

## Acceptance criteria

- [ ] `AnalyticsProtocol`, `NoOpAnalytics` and `FirebaseAnalyticsHelper` exist; the app defaults to NoOp.
- [ ] Unit tests: every event name and parameter constant equals the Android value (a parity test reading Android's
      constants or a shared fixture).
- [ ] Unit tests: debug configuration and a missing plist both select NoOp; Firebase is never configured then.
- [ ] Unit tests: `FirebaseAnalyticsHelper` forwards event name, params, screen name, non-fatal exception and log
      message to injected closures (same injection pattern as Android).
- [ ] Call sites emit the Android-equivalent events for chat, history, language/translation change, verse taps,
      chapter reader, feedback, church finder, contact and TTS if present on iOS; a test asserts each.
- [ ] `PrivacyInfo.xcprivacy` lists the Firebase data types; `NSPrivacyTracking` is `false`; a test or script
      check validates it.
- [ ] The build has no AdSupport / IDFA dependency and no `NSUserTrackingUsageDescription`; a check asserts this.
- [ ] `ios-testflight.yml` writes the plist from a secret (placeholder-safe when empty) and uploads dSYMs; the
      workflow step is linted and covered by `scripts/test_ios_testflight.py`-style tests.
- [ ] `ios-ci.yml` builds and tests without the secret.
- [ ] Privacy policy updated in all 11 languages; `frontend` legal tests and the BITB-328 guard pass.
- [ ] `docs/secrets-inventory.yaml` and `ios/README.md` document the secret and owner steps.
- [ ] Owner step: register the iOS app in the Firebase console (bundle `org.voxquieta.app`) and add the
      `GOOGLE_SERVICE_INFO_PLIST` secret (base64), then dispatch TestFlight and confirm events appear in GA4 and a
      test crash in Crashlytics.
- [ ] Owner step: update the App Store Connect App Privacy answers to match the manifest.

## Out of scope

- Android changes, new analytics events, dashboards (BITB-137), consent UI (unless Android has one), IDFA/ATT,
  Firebase Performance, Remote Config, Messaging.
- Web frontend analytics.

## Open questions

- Stage 1 to confirm from the code which Android events have an iOS counterpart and what Android's consent
  behaviour is; the answers fix the event list above.
- Stage 1 to pick the exact Firebase SDK version and confirm the IDFA-free product is available for it.

## Plan

_(Stage 1 fills this in.)_
