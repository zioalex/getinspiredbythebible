---
id: BITB-087
status: done
priority: P1
kind: feature
size: XL
rank: 250
milestone: R2
created: 2026-07-29
depends_on: [BITB-085, BITB-086, BITB-109]
prs: [1430, 1432, 1439, 1441, 1442, 1557, 1574]
follow_ups: [BITB-422, BITB-425, BITB-556]
---

# BITB-087: iOS App v1 — Provisional SwiftUI Chat Parity, TestFlight-Ready

**Migration note (2026-11-13, status):** Gated Later / Platform Expansion; unscheduled. Blocked on BITB-085 closure, an observed Turnstile probe pass, and hard prerequisites BITB-086 and BITB-109.
**Migration note (2026-11-13, size):** Provisional XL (4–6 implementation weeks after all gates; excludes BITB-088 and App Review)
**Part of:** the iOS delivery plan — Stage 4 of BITB-084 → BITB-085 → BITB-086 → BITB-109 → **BITB-087** → BITB-088.

## User Story

**As an** iPhone user, **I want** a Vox Quieta app that opens, lets me ask a question, streams a
Scripture-grounded answer with tappable verse references, remembers my conversations, and speaks my
language, **so that** I get the same companion Android users already have.

## Spec (confirmed with the owner 2026-12-14)

**Release goal.** The next release train (R2) ships an iPhone app **as a TestFlight build**
(Tier 1 below). The public App Store listing (BITB-088) follows R2, because App Review latency and
possible rejection are outside our control and must not slip the release.
**Changed 2026-12-28 (owner):** BITB-088 is now part of R2, so R2 also waits for the App Store listing.

**Approach.** Native SwiftUI, iOS 17.0 minimum, iPhone-only; consume server `citations` spans (no
verse regex); SwiftData; NoOp analytics; no donate entry point; KMP deferred. This confirms
BITB-085's working assumption (option C).

**Non-functional requirements.** All 11 locales including `ar` RTL; light/dark; Dynamic Type at the
largest accessibility size; VoiceOver on messages and verse links; no new permission prompts; the
Android app, backend and web are untouched.

**Out of scope.** App Store submission (BITB-088), Tier 2 features, iPad layouts, push/widgets.

### Owner actions required before a TestFlight build can exist

None of these can be done by an agent; the Apple account and a physical iPhone are owner-only.
Work proceeds in parallel (the Swift core below needs none of them), but the TestFlight build is
blocked until they are done.

- [x] Owner step: enrol in the Apple Developer Program (individual enrollment, done 2026-12-17).
- [x] Owner step: confirm the Team ID from Membership details (`FNA6JTX2D2`, not a secret).
- [x] Owner step: record the listing developer name in `docs/ios/delivery-approach.md`. (owner confirmed 2026-12-29)
- [x] Owner step: create the App Store Connect record and reserve the bundle id
      (`org.voxquieta.app` registered as an explicit App ID and the app record "Vox quieta"
      created, 2026-12-17; the bundle id cannot change after first submission).
- [x] Owner step: create the App Store Connect API key and add the four secrets and three variables
      for slice 4 (done by the owner 2026-12-17, names in `ios/README.md`; never commit the `.p8`
      file, key id or issuer id).
- [x] Owner step: confirm the key role is enough for cloud signing: if signing fails with a
      permissions message, recreate the key with **Admin** access and replace the key secrets. (TestFlight uploads from the workflow succeeded, so signing works)
- [x] Owner step: if the archive step reports no registered devices (a development profile needs
      one), register your iPhone in the developer portal Devices list and dispatch a new run. (TestFlight uploads from the workflow succeeded; no action needed)
- [x] moved to BITB-556: Owner step (recommended): move the secrets to a GitHub Environment restricted to `main` and
      add `environment:` to the job. Under the current repository-level secrets, anyone with write
      access can dispatch a branch and read them.
- [x] Owner step: answer the App Store Connect App Privacy questionnaire: user chat text is sent to
      the Vox Quieta server. The privacy manifest (no tracking, no collected data types) does not
      replace the questionnaire. (owner confirmed 2026-12-29, see BITB-439)
- [x] Owner step: dispatch `iOS TestFlight` once with `dry_run` ticked and confirm archive and
      export succeed (the workflow appears in the Actions tab only after it is merged). (TestFlight uploads from the workflow succeeded)
- [x] Owner step: dispatch it again without `dry_run` and confirm the build appears in TestFlight. (TestFlight uploads from the workflow succeeded)
- [x] Owner step: add yourself as an internal tester and install the build. (owner has been testing TestFlight builds on the phone)
- [x] Owner step: decide the build machine: GitHub-hosted macOS runner (decided with slice 4).
- [x] Owner step: record the macOS runner cost after the first runs (billed at a multiplier). (not needed: owner confirmed 2026-12-29 the builds run on the GitHub-hosted runner)
- [x] Owner step: run the Turnstile WKWebView probe on a physical iPhone (owner confirmed done 2026-12-29)
      (`docs/ios/turnstile-wkwebview-probe.md`) and record the observed result. If no token can be
      obtained, stop: every POST would 403.
- [x] Owner step: confirm the signing strategy (decided 2026-12-17: cloud-managed signing, no `match`).

### Slice 2 spec (confirmed with the owner 2026-12-16): app shell, chat + history

- **Project:** XcodeGen. A committed `ios/project.yml` generates `VoxQuieta.xcodeproj` (never
  committed) in CI and on a Mac. App target `VoxQuieta` (iPhone only, iOS 17.0) depends on the
  local `VoxQuietaCore` package. Bundle id `org.voxquieta.app` (registered 2026-12-17).
- **In scope:** streaming chat UI over `VoxQuietaCore` (SSE + Turnstile coordinator + citation
  renderer); tappable verse citations opening a verse sheet; SwiftData conversation history,
  readable offline; settings (translation, theme light/dark/system, Privacy/Terms/About links);
  the session message limit with the friendly "take a break" message and a new-session action;
  `WKWebView` Turnstile host feeding `TurnstileTokenStore`; no-network handling.
- **Out of scope for slice 2:** localization beyond English keys (slice 3), chapter reader,
  language picker, feedback, TestFlight signing/upload (slice 4), analytics (NoOp only).
- **Config:** the API base URL and Turnstile site key come from an xcconfig file
  (`ios/Config/Release.xcconfig`, values injected by CI or the owner, never committed as literals
  in Swift sources).
- **Owner step:** fill the API base URL and Turnstile site key in the xcconfig for real builds.
- **CI:** `ios-ci.yml` gains an `xcodegen generate` + `xcodebuild build test` job for the
  simulator, unit tests only; the no-verse-regex guard also scans the app target.

### Slice 4 spec (confirmed with the owner 2026-12-17): signing and TestFlight upload

Decisions (owner answers): **cloud-managed signing** with the App Store Connect API key (no
certificate repository), **plain `xcodebuild`** (archive, then export with `destination upload`;
no fastlane yet, BITB-088 adds it), **manual `workflow_dispatch` only** (tag-triggered releases
stay in BITB-088), and the GitHub secret and variable names proposed below.

- **Workflow:** `.github/workflows/ios-testflight.yml`, `workflow_dispatch` only, GitHub-hosted
  `macos-15-intel`, `permissions: contents: read`, a `timeout-minutes`, a concurrency group that
  does not cancel a running upload. Input `dry_run` (default `false`): archive and export without
  uploading, to prove signing before the first upload.
- **Secrets:** `APPSTORE_ISSUER_ID`, `APPSTORE_KEY_ID`, `APPSTORE_KEY_P8` (base64 of the `.p8`),
  `APPLE_TEAM_ID`. **Variables:** `IOS_API_BASE_URL`, `IOS_TURNSTILE_SITE_KEY`, `IOS_FRONTEND_URL`.
  The job fails closed with a named message when any is empty, and never prints a value.
- **Config injection:** a script writes the git-ignored `ios/Config/Local.xcconfig` from the
  variables (the xcconfig double-slash comment gotcha handled, values validated: https only, no
  whitespace, quotes, dollar signs or newlines). The `.p8` is written to the runner temp directory
  with owner-only permissions and removed in an `always()` step.
- **Build number:** `CURRENT_PROJECT_VERSION` = run number * 10 + run attempt (strictly
  increasing, re-runs do not collide); marketing version stays `0.1.0` until BITB-088.
- **App Store Connect prerequisites found while planning:** the app has no app icon and no privacy
  manifest, and uploads without them are rejected or warned at processing. This slice adds an
  `Assets.xcassets` with a 1024 px opaque `AppIcon` (rendered from the existing brand icon vector
  with the rounded corners removed, no alpha) and `PrivacyInfo.xcprivacy` declaring the
  `UserDefaults` required-reason API (reason CA92.1), no tracking, no collected data types.
- **Tests:** a Python test (`scripts/test_ios_testflight.py`, run by `make test-scripts`) for the
  config writer, the export options, the build number and the secrets guard, plus structural
  assertions on the workflow (dispatch only, no `pull_request_target`, no secret echoed, `.p8`
  cleanup present) and on the icon and privacy manifest. The real signing and upload cannot run
  in CI without secrets: the first `workflow_dispatch` after merge is the authoritative test.
- **Owner steps:** see the list under *Owner actions required* (API key role, first dry run, first
  upload, add yourself as an internal tester).

### Build slices (delivered in order)

1. **Core package scaffold** (`ios/VoxQuietaCore`, Swift Package, Foundation only, no UIKit):
   domain models, SSE parser, Turnstile state machine behind a token-provider protocol, citation
   span renderer, plus XCTest tests, the no-regex CI grep guard and `ios-ci.yml`. Runs without an
   Xcode project, an Apple account or a device.
2. **App shell**: Xcode project, SwiftUI chat, SwiftData history, settings, pickers.
3. **Localization**: `scripts/generate_ios_strings.py` + CI missing-key check.
4. **TestFlight**: signing + upload lane (shared with BITB-088's fastlane work).

Slice 1 is the first PR; later slices are separate PRs against this story.

### Slice 1 status

Landed in the slice 1 PR (all code written without a Swift toolchain in the authoring sandbox;
**nothing was compiled or run locally**, so the macOS CI run in `ios-ci.yml` is the authoritative
gate and any compile error it finds is a slice 1 fix):

- `ios/VoxQuietaCore` Swift package (Foundation only): Codable models (verse, correction, crisis
  resources, citation span, chat request), SSE parser (AsyncSequence adapter plus a synchronous
  helper), `TurnstileCoordinator` and `TurnstileTokenStore`, `CitationRenderer`.
- XCTest suite: SSE fixtures, Turnstile state machine, citation rendering across all 11 languages
  and the corrupt-span cases.
- `scripts/check_ios_no_verse_regex.sh` (with `--self-test`), `.github/workflows/ios-ci.yml`,
  `ios/README.md`, `make ios-test`, AGENTS.md updates.

Not done in slice 1 (stay open): slices 2 to 4, every owner step above, the acceptance criteria
below, XCUITest tier.

Deliberate deviations and known gaps (recorded after independent verification):

- **Inline citation cases.** The citation tests inline 27 cases instead of loading the shared
  `tests/fixtures/` corpus. The verifier confirmed all 27 against the real server
  `extract_citation_spans`. Follow-up for slice 2: load the shared fixture as a SwiftPM test
  resource so the cases cannot drift.
- **Turnstile is POST-only on iOS.** Android also attaches an already cached token to GET
  requests (and consumes it); iOS does not, as this story's Spec says.
- **Occurrence rule.** The server counts `occurrence` among the spans it returns, which never
  overlap. The renderer therefore resolves spans longest text first (ties: input order) and does
  not count a literal match that overlaps an already-resolved span with a different text (same-text
  spans are counted among themselves, so repeated references keep every link), so "John 3:1" after
  "John 3:16" or "John 3:16" inside "1 John 3:16" still resolve.
- **Concurrent POSTs** may read the same cached token (the provider hands out the cached token
  until it is reset), so one of them can 403 and retry.
- **First streaming response body is not closed on a 403 retry**: the coordinator is generic over
  the response type and cannot close it; the app-target `send` closure must cancel or drain it.

### Slice 2 status

Written in the authoring sandbox **without a Swift toolchain or Xcode: nothing was compiled, no test
was run**. The macOS `App build and test (macOS)` job in `ios-ci.yml` is the first compile and the
authoritative gate; expect compile fixes there (they are slice 2 fixes). Only the guard, its
self-test, shellcheck, yamllint/prettier and `make backlog-check` ran locally.

Landed:

- `ios/project.yml` (XcodeGen): app `VoxQuieta` (iPhone only, iOS 17.0, `org.voxquieta.app`), unit
  test target `VoxQuietaTests`, local `VoxQuietaCore` package, scheme with a test action,
  `Config/{Base,Debug,Release}.xcconfig` with **empty** `API_BASE_URL`, `TURNSTILE_SITE_KEY`,
  `FRONTEND_URL` exposed as `VQ_*` Info.plist keys; optional git-ignored `Config/Local.xcconfig`.
  Info.plist carries only `ITSAppUsesNonExemptEncryption=false` plus the config keys; no permissions,
  no ATS exceptions.
- `ios/App/VoxQuieta`: URLSession `APIClient` (chat stream via `bytes(for:).lines` + `SSEParser`,
  finalize, translations, chapter) behind `TurnstileCoordinator`; SwiftData history (citation spans
  stored as JSON and rebuilt offline); UserDefaults preferences (translation, theme, session counter
  with the BITB-023 limit of 10 and reset on new session); `ChatViewModel` and friends as
  `@Observable` classes over protocols; chat UI with tappable citation links (`MessageText`), verse
  sheet, conversations list with delete, settings (translation, theme, Privacy/Terms/About links, no
  donate), "take a break" banner with New session, offline banner, config-error screen;
  `TurnstileWebController` (hidden `WKWebView`, token/expiry/error to `TurnstileTokenStore`, reload
  with backoff on widget error).
- `ios/App/VoxQuietaTests`: ChatViewModel (streaming, citations, errors, limit, new session),
  SwiftData store (in-memory), preferences, request construction and 403-retry through a fake
  transport, config-error state, 11-language citation display, verse sheet and settings models.
- `ios-ci.yml` `app-tests` job, guard scope extended to the app target (`*Tests/` excluded),
  `make ios-app-test`, README and AGENTS.md.

Decisions and open items:

- The request sends `supports_crisis_card: false`: the app has no crisis card UI yet, so the server
  must put the crisis text into the reply. The structured crisis card is a Tier 2 follow-up.
- The session limit is the compiled-in fallback (10), not the server `GET /config` value; the server's
  own 429 `session_lifetime_limit` response is also handled. Fetching `/config` (limit, max message
  length) is open.
- Assistant text is shown as plain text with citation links; markdown is not rendered yet.
- Follow-up chips, verse panel, chapter reader, language picker, feedback, splash and an app icon
  are not in slice 2 (stay in Tier 1 for later slices).
- `SWIFT_VERSION` is `5.0` (Swift 5 language mode under whatever Xcode the runner has).
- The Turnstile widget script address is assembled from parts in `TurnstileHTML` so no address literal
  sits in the sources; confirm the widget loads on a physical iPhone (BITB-085 probe) before TestFlight.
- Strings are `String(localized:defaultValue:)` in `Strings.swift` with a matching English-only
  `Localizable.xcstrings` (generated once from that file); slice 3's generator takes over.
- Verifier fixes: finalize sends platform `"web"` (the backend only accepts web/android) through
  one constant, follow-up BITB-425 makes the server accept `"ios"`. Chat recovery now follows
  Android BITB-320 (finalize after an `error` event, after a network error or timeout once text
  arrived, after EOF; skipped above 8,000 characters; the answer trailer is stripped with plain
  substring search when finalize fails). A generation counter stops a cancelled stream from touching
  a newer thread or session. The UI language follows `Locale.preferredLanguages` mapped to the 11
  supported codes (overridable through `AppPreferences.setLanguageCode` for slice 3). An unanswered
  user turn is dropped from the history sent to the server; assistant follow-ups are echoed back
  like Android (BITB-254). `scripts/ios_pick_simulator.sh` picks the simulator for CI and
  `make ios-app-test`. The test target no longer lists the `VoxQuietaCore` package itself: it
  reaches it through the host app (if CI cannot resolve `import VoxQuietaCore` in tests, add the
  package dependency back). Docs say Xcode 16+.
- Slice 1 follow-up still open: load the shared `tests/fixtures/` corpus as a test resource.

#### Follow-ups

- BITB-425: the backend finalize request must accept `"ios"`; the app then switches one constant.

### Slice 4 status

Landed in the slice 4 PR:

- `.github/workflows/ios-testflight.yml` (dispatch only, `dry_run` input, cloud-managed signing,
  `xcodebuild archive` + `-exportArchive`, key and generated config removed in an `always()` step).
- `scripts/ios_testflight.py` (`check-env`, `write-xcconfig`, `export-options`, `build-number`,
  `write-key`) with `scripts/test_ios_testflight.py` (config writer, secret-leak, build number,
  key permissions, workflow, icon and privacy manifest assertions).
- App Store Connect prerequisites: `Assets.xcassets` with a 1024 px opaque `AppIcon` (rendered by
  `scripts/render_ios_app_icon.js` from the brand SVG with square corners), `PrivacyInfo.xcprivacy`
  (UserDefaults, reason CA92.1; no other required-reason API found in the app sources), and
  `ASSETCATALOG_COMPILER_APPICON_NAME` in `ios/project.yml`.
- `ios/README.md` section "TestFlight upload (slice 4)", AGENTS.md CI table line.
- Helper subcommands: `check-env`, `write-xcconfig`, `write-key`, `export-options`, `build-number`,
  `destination` (dry run to export/upload), `pick-xcode`, `scrub-logs`.
- Hardening from verification: explicit Xcode selection (optional `xcode_version` input), archive
  contents check (privacy manifest and compiled icon), log scrubbing before the failure artifact
  upload, `persist-credentials: false`, and an actionlint job for the workflow in
  `scripts-tests.yml`.

**Honest caveat:** no Swift toolchain, Xcode or Apple account was available when this was written.
The Python helpers and the YAML/plist/JSON structure are tested; the `xcodebuild` flags, the
ExportOptions keys, the asset catalog and the XcodeGen resource handling were never run. The first
real `workflow_dispatch` after merge is the authoritative test, and a failure there is a slice 4 fix.

## Definition of Done for "v1"

**v1 ends at a TestFlight build that a real person can use for a week without hitting a wall.**
It is not the App Store submission (BITB-088) and it is not full Android feature parity. Scope is
split into two tiers deliberately, because "same features as Android"
(`docs/ROADMAP.md:219`) is 21k lines of Kotlin across 144 files and is not a first release.

### Tier 1 — in v1 (the vertical slice that makes the app worth opening)

| Capability | Android reference |
|---|---|
| Streaming chat over SSE | `data/streaming/EventSourceParser.kt`, `ChatRepositoryImpl.kt` |
| Turnstile token attachment + 403 retry | `interceptors/TurnstileInterceptor.kt`, `security/TurnstileManager.kt`, `components/TurnstileWebView.kt` |
| Tappable verse citations → verse detail | `components/VerseChip.kt`, `VerseDetailBottomSheet.kt`, `InlineVerseCard.kt` |
| Verse panel (semantic + cited) | `components/VersesPanel.kt` |
| Chapter reading view | `GET /api/v1/scripture/chapter/{book}/{chapter}` |
| Translation picker | `components/TranslationPickerBottomSheet.kt`, `data/preferences/TranslationPreferences.kt` |
| UI language picker (11 locales) | `components/LanguagePickerBottomSheet.kt`, `utils/LocaleApplier.kt` |
| Conversation history, offline-readable | `data/local/*` (Room), `ConversationsScreen.kt` |
| Session message limit + friendly "take a break" | `data/preferences/SessionPreferences.kt`, BITB-023 |
| Thumbs up/down feedback | `components/FeedbackControls.kt`, `POST /api/v1/feedback` |
| Light/dark theme | `data/preferences/ThemePreferences.kt`, `presentation/theme/` |
| Settings with Privacy / Terms / About links | `SettingsScreen.kt`, `utils/LegalUrls.kt` |
| Offline/no-network handling | `utils/NetworkMonitor.kt` |
| Splash | `SplashScreen.kt` |

### Tier 2 — explicitly deferred to a follow-up story after v1 is on TestFlight

Church finder (`ChurchFinderBottomSheet.kt`, `POST /api/v1/church/search`), contact form
(`ContactFormBottomSheet.kt`), in-app changelog (`ChangelogScreen.kt`), What's New sheet
(`WhatsNewBottomSheet.kt`), About intro sheet (`AboutIntroBottomSheet.kt`, itself BITB-082 on
Android), language-mismatch switch banner (`LanguageSwitchBanner.kt`), diagnostic report
(`DiagnosticReportBottomSheet.kt`, `utils/LogCollector.kt`), suggested follow-ups (BITB-080).

**File that follow-up story when v1 lands, not now** — its scope depends on what v1 teaches.

## Architecture

Mirror the Android layering rather than inventing a new one; the port is then mechanical and
reviewable, and every question of "how should this behave?" has a Kotlin answer to read.

```text
VoxQuieta/
  Domain/        Message, Conversation, Verse, ChatRequest/Response   ← mirrors domain/models/
  Data/
    Remote/      APIClient (URLSession), endpoint enum               ← mirrors BibleApiService.kt
    Streaming/   SSE parser over URLSession.bytes                    ← mirrors EventSourceParser.kt
    Local/       SwiftData models + store                            ← mirrors data/local/ (Room)
    Prefs/       UserDefaults-backed settings                        ← mirrors data/preferences/
  Presentation/  SwiftUI views + @Observable view models             ← mirrors presentation/
  Security/      TurnstileCoordinator + WKWebView host               ← mirrors security/
  Analytics/     AnalyticsProtocol + NoOp + real impl                ← mirrors analytics/
```

Notes that matter:

- **SSE.** `URLSession.bytes(for:)` gives an `AsyncSequence` of lines; the parsing rules are already
  written down in `EventSourceParser.kt` — `data:` prefix, `[DONE]` sentinel, `type` field
  discriminating `metadata` / content / `completion`, unknown keys ignored. Match its
  lenient-parsing posture exactly; the backend adds optional fields over time on purpose
  (`api/chat/service.py:1380-1381`).
- **Turnstile is the highest-risk component, so build it first.** The full state machine, from
  `TurnstileInterceptor.kt`: header `X-Turnstile-Token` on POSTs only; tokens are **single-use** and
  consumed on every attached-token request regardless of status; on 403 reset the widget, wait
  longer (8s vs 5s), retry **exactly once**; fail open on timeout so the server's 403 surfaces
  instead of a hung UI. BITB-085 must already have proved a WKWebView can obtain a token — if it
  cannot, stop and revisit the approach rather than shipping an app whose every POST 403s.
- **No verse regex.** Citations come from BITB-086's `citations` spans after BITB-109 proves the
  contract in the web client; locate them by literal
  `text` + `occurrence` substring search rather than offset arithmetic (Swift `String` indexing
  makes offsets awkward, and the contract is designed to allow this). Degrade to plain text when the
  field is absent. **A hand-written `NSRegularExpression` citation grammar is a rejected design** —
  it would be the fourth dialect of audit finding A1.
  (Offsets: superseded by BITB-422, verified offsets are now used first.)
- **Deployment target.** Decide and record. Default recommendation: **iOS 17.0 minimum** — SwiftData
  and the Observation framework both require 17, and going lower means CoreData plus
  `ObservableObject` for no user benefit. Android's floor is minSdk 26 / Android 8
  (`android/app/build.gradle.kts`), i.e. deliberately generous; iOS device longevity means a 17
  floor still reaches essentially every device in use.

## Localization

255 strings (`android/app/src/main/res/values/strings.xml`) × 11 languages. This is the largest
non-obvious cost in the story and the most likely place to create permanent drift.

- Reuse existing translations. Android `strings.xml` and web `frontend/messages/*.json` already
  contain almost every string this app needs, in every locale. **Write a conversion script**
  (`scripts/`) that produces `.xcstrings`/`.strings` from one of those sources rather than
  hand-copying — hand-copying 2,805 strings will produce errors and cannot be re-run when a string
  changes.
- Only translate genuinely new iOS-only strings by hand.
- Mirror the Android `translation-validation` CI job (`.github/workflows/android-ci.yml`): a missing
  key in any locale must fail CI, not surface as an English string in a Korean UI.
- RTL (`ar`) is a first-class layout requirement, not a checkbox. Use leading/trailing, never
  left/right.
- iOS gives per-app language switching for free in Settings once the app declares its
  localizations, but the app still needs its **own** in-app picker to match Android
  (`LanguagePickerBottomSheet.kt`) and to stay consistent with the language the backend is told to
  answer in.

## Analytics, Crash Reporting, and Privacy

- Mirror the Android indirection: an `AnalyticsProtocol` with a **NoOp default**
  (`analytics/AnalyticsHelper.kt` + `NoOpAnalyticsHelper.kt` + `FirebaseAnalyticsHelper.kt`), and
  disabled entirely in debug builds — Android does this via `FIREBASE_ENABLED=false` in the debug
  build type (`android/app/build.gradle.kts`).
- Whatever is chosen becomes an **App Privacy disclosure** and a `PrivacyInfo.xcprivacy` entry in
  BITB-088. Every SDK added here is a compliance obligation there, so add none casually. Shipping v1
  with **NoOp only** is a legitimate, defensible choice that keeps the first privacy label minimal.
- The app collects no location and needs no permissions beyond network — Android requests only
  `INTERNET` and `ACCESS_NETWORK_STATE` (`AndroidManifest.xml:5-6`). **Keep it that way.** Do not
  add a permission prompt to v1.

## Acceptance Criteria

- [x] A user can ask a question and watch a streamed answer render, against **production**, on a
      physical iPhone. (owner device checks, 2026-12-28)
- [x] Turnstile: POSTs carry `X-Turnstile-Token`; a token is never reused; a 403 triggers one reset
      + retry; a token timeout fails open rather than hanging the UI. Covered by unit tests over the
      coordinator, mirroring the Android interceptor's tests.
- [x] Every citation in `citations` is tappable and opens the verse; a message whose `citations` is
      absent or malformed renders as readable plain text. (taps: owner device check 2026-12-28; malformed or absent: unit tests)
- [x] **No verse-reference regex exists anywhere in the iOS codebase** — enforced by a CI grep, not
      by reviewer diligence.
- [x] Conversations persist across cold launch and are readable with the network off. (owner confirmed 2026-12-29)
- [x] The session message limit shows the same friendly "take a break" message as the other clients
      (BITB-023) and offers a new session. (owner confirmed on TestFlight 2026-12-29, BITB-471, BITB-554)
- [x] All 11 locales render, including `ar` in RTL, with no missing-key fallbacks. CI fails on a
      missing key. (owner confirmed 2026-12-29: language switch and Arabic; missing keys fail the `string-catalog` CI job)
- [x] Light and dark mode both correct; Dynamic Type at the largest accessibility size does not clip
      or truncate the chat input or verse cards; VoiceOver reads messages and verse links. (owner confirmed 2026-12-29)
- [x] Safe areas correct on a notched device, including with the keyboard raised. (owner checked with large text and the keyboard raised, 2026-12-29)
- [x] A TestFlight build is installed and used by at least one real device for a week without a
      blocking defect. (owner confirmed 2026-12-29)
- [x] No donate/Ko-fi entry point ships (BITB-085's recorded decision; BITB-074 must not add one). (checked in `ios/` 2026-12-29)
- [x] No new permission prompts. (no `UsageDescription` key in `ios/`, checked 2026-12-29)
- [x] Backend and other clients are untouched — the diff outside the iOS directory (plus the
      localization script and CI) is empty. (PRs 1430 to 1442 touch only iOS, docs, scripts, CI, `AGENTS.md` and `Makefile`)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).

## Tests to Add

Per the AGENTS.md testing rule, and mirroring the Android tiering (46 JVM test files, 7 Compose UI
tests in a **separate** Gradle task — see `android/COMPOSE_TESTS.md`):

- **XCTest unit tests** for: the SSE parser (against captured real fixtures, including the
  `metadata` → content → `completion` sequence, `[DONE]`, malformed lines, and unknown fields);
  the Turnstile state machine (single-use, 403-retry-once, fail-open); citation-span rendering
  including the malformed/absent cases; the SwiftData store; preference persistence.
- **Parametrized cross-language tests** across all 11 languages for citation rendering — the
  AGENTS.md multilingual rule applies to iOS the moment it renders citations. Reuse the shared
  corpus in `tests/fixtures/` (PR #906) rather than writing an iOS-only one.
- **XCUITest UI tests as a separate, non-required CI tier initially**, exactly as
  `android/COMPOSE_TESTS.md` did for Compose — a flaky new UI tier must not block merges while it
  stabilises. Document the promotion checklist the same way.
- **A CI grep** asserting no regex literal matching chapter:verse patterns exists in the Swift
  sources. This is the guard that keeps the "no fourth parser" promise after the author who made it
  has moved on.

## Files Likely to Change

| Path | Change |
|---|---|
| `ios/` | **New** — Xcode project, mirroring the top-level `android/` convention |
| `ios/README.md` | **New** — setup, build, test, mirroring `android/README.md` |
| `scripts/generate_ios_strings.py` | **New** — `strings.xml` / `messages/*.json` → `.xcstrings` |
| `.github/workflows/ios-ci.yml` | **New** — build + unit tests on a macOS runner (BITB-088 adds publishing) |
| `docs/ios/delivery-approach.md` | Updated with what the build actually taught |
| `AGENTS.md` | Repository-layout, testing, and pitfalls sections gain the iOS client |
| `Makefile` | `ios-test` target beside `android-test` |

## Out of Scope

- App Store submission, store metadata, screenshots, privacy label — **BITB-088**.
- Tier 2 features listed above.
- **iPad-optimised layouts.** Ship iPhone-only for v1 and say so in App Store Connect; a stretched
  iPhone UI on a 13" iPad is a worse first impression than not supporting it.
- **Apple Watch, widgets, Siri/App Intents, Live Activities, push.** No push exists on any platform
  today; adding it to iOS first is a product decision (see BITB-084 *Out of Scope*).
- **An iOS equivalent of in-app updates.** `InAppUpdateManager.kt` uses the Play Core API; there is
  no iOS counterpart. If a "please update" nudge is wanted later it needs a version check against
  the backend `/config` endpoint — a separate story, not a silent addition.
- Sign in with Apple — the app has no accounts and offers no third-party login, so Guideline 4.8
  does not apply. Do not add auth to "look complete".

## Related

- **BITB-086** — the citation contract that keeps a fourth parser out of this codebase.
- **BITB-109** — the hard prerequisite that proves the contract's parity and failure behavior.
- **BITB-085** — the approach decision and the Turnstile feasibility proof this story assumes.
- **BITB-088** — the release pipeline that takes this to the App Store.
- **BITB-012** — the Android-to-production precedent for how this repo ships a store app.
- **BITB-023** — the session-limit UX this must match.
- **BITB-059 / audit A1** — why the no-regex constraint is non-negotiable.
