# Vox Quieta iOS

Native SwiftUI iPhone app (BITB-087), mirroring the Android app's layering. The approach, the
delivery plan and the Turnstile feasibility probe are in `docs/ios/`.

**Status: slice 2 of 4.** The Foundation-only core package (slice 1) and the SwiftUI app shell
(slice 2: streaming chat, citation links, verse sheet, SwiftData history, settings, session limit,
offline banner, Turnstile WKWebView host) exist. Slice 2 was written without a Swift toolchain, so
the macOS CI run is its first compile. There is no localization generator yet (slice 3, the app is
English-only) and no TestFlight lane (slice 4).

## Layout

```text
ios/
  project.yml               XcodeGen spec: app VoxQuieta (iPhone, iOS 17) + VoxQuietaTests
  Config/                   Base/Debug/Release.xcconfig: empty API_BASE_URL, TURNSTILE_SITE_KEY,
                              FRONTEND_URL placeholders (+ optional git-ignored Local.xcconfig)
  App/VoxQuieta/            App target sources (SwiftUI, Observation, SwiftData)
    Config/                 AppConfig: reads the VQ_* Info.plist keys, reports missing settings
    Domain/                 ChatMessage, ConversationSummary, VerseTarget
    Data/Remote/            APIEndpoint, APIClient (URLSession + TurnstileCoordinator), HTTPTransport
    Data/Local/             SwiftData StoredConversation/StoredMessage + ConversationStore
    Data/Prefs/             UserDefaults-backed translation, theme, session counter (BITB-023)
    Security/               TurnstileWebController (hidden WKWebView) + widget page
    Presentation/           @Observable view models, SwiftUI views, MessageText (citation links)
    Resources/              Localizable.xcstrings (English keys only until slice 3)
  App/VoxQuietaTests/       XCTest unit tests for the app target
  VoxQuietaCore/            Swift package: pure Foundation, no UIKit/SwiftUI/WebKit
    Package.swift           swift-tools-version 5.9, iOS 17 + macOS 14
    Sources/VoxQuietaCore/
      Models.swift          Verse, Correction, CitationSpan
      CrisisResources.swift crisis_resources payload
      ChatRequest.swift     POST body (snake_case keys)
      StreamEvents.swift    metadata / content / completion / crisis / error events
      SSEParser.swift       line parser + AsyncSequence adapter (mirrors EventSourceParser.kt)
      TurnstileCoordinator.swift  POST-only, single-use, 403 retry once, fail open
      TurnstileTokenStore.swift   token holder with injectable sleep (host feeds it tokens)
      CitationRenderer.swift      message + server citation spans -> text/citation segments
    Tests/VoxQuietaCoreTests/     XCTest suite
```

The app target's Turnstile WKWebView host and `URLSession` client plug into
`TurnstileTokenProvider` and `TurnstileCoordinator.perform(_:send:statusCode:)`.

## Configuration (placeholders, never literals)

The API base address, the Turnstile site key and the web app address are build settings read from
`Config/*.xcconfig` and exposed to the app through Info.plist (`VQ_API_BASE_URL`,
`VQ_TURNSTILE_SITE_KEY`, `VQ_FRONTEND_URL`). They are **empty in the repository**: the app builds and
the unit tests pass, and the app shows an in-app "App not configured" screen instead of calling the
network. Put real values in `ios/Config/Local.xcconfig` (git-ignored, included automatically by
Debug and Release) or let CI inject them for release builds (slice 4). In an xcconfig a double
slash starts a comment, so write an address as the scheme, a colon, a slash, `$()`, a slash, then
the host. Never write an address or key in a Swift source.

## No verse regex (non-negotiable)

Verse references are detected by the backend and sent as `citations` spans (BITB-086). The iOS
client locates them by literal substring search of the span `text` plus its `occurrence`, never by
offsets and never by a regular expression. `scripts/check_ios_no_verse_regex.sh` fails the build if
any non-test Swift source uses `NSRegularExpression`, `Regex`, `.regularExpression`, or a
chapter:verse regex literal. Do not add a fourth parser (BITB-059). The scan covers the app target
(`ios/App/VoxQuieta`) and skips test directories (`Tests/`, `*Tests/`).

## Setup

The core package needs only a Swift 5.9+ toolchain (it is Foundation-only, so it also builds on
Linux). The app target needs a Mac with Xcode 16+ and XcodeGen:

```bash
brew install xcodegen
cd ios && xcodegen generate     # writes VoxQuieta.xcodeproj (git-ignored)
open VoxQuieta.xcodeproj        # run on a simulator; unconfigured builds show the config screen
```

To run against a real server, create `ios/Config/Local.xcconfig` with `API_BASE_URL`,
`TURNSTILE_SITE_KEY` and `FRONTEND_URL`, then regenerate and rebuild. No Apple account or device
is needed for the simulator and the unit tests.

## Build and test

```bash
cd ios/VoxQuietaCore
swift build
swift test

# From the repository root: guard (+ its self-test) and the Swift tests
make ios-test

# App target: guard, xcodegen generate, then xcodebuild test on a simulator (macOS only).
# scripts/ios_pick_simulator.sh chooses the simulator: the newest available iPhone on an iOS
# runtime between 17.0 and the selected Xcode's SDK. Set IOS_SIMULATOR_UDID to force one.
make ios-app-test

# Guard only (works without Swift)
bash scripts/check_ios_no_verse_regex.sh
bash scripts/check_ios_no_verse_regex.sh --self-test
```

CI (`.github/workflows/ios-ci.yml`) runs the guard on Linux, `swift build` plus `swift test` for the
core package on a macOS runner, and the `App build and test (macOS)` job (XcodeGen, then
`xcodebuild build-for-testing` and `test-without-building` on the first available iPhone simulator,
with empty config placeholders) for every change under `ios/`.

## Owner actions required before a TestFlight build can exist

None of these can be done by an agent (the Apple account and a physical iPhone are owner-only).
Tracked on BITB-087.

- [ ] Enrol in the Apple Developer Program (US$99/yr; the individual route is fastest;
      an organization needs a D-U-N-S number) and record the listing developer name in
      `docs/ios/delivery-approach.md`.
- [ ] Create the App Store Connect record and reserve the bundle id (`org.voxquieta.app` is the
      candidate; it cannot change after first submission).
- [ ] Decide the build machine (own Mac, or GitHub-hosted macOS runners at a billing multiplier)
      and record the cost.
- [ ] Run the Turnstile WKWebView probe on a physical iPhone
      (`docs/ios/turnstile-wkwebview-probe.md`) and record the observed result. If no token can
      be obtained, stop: every POST would 403.
- [ ] Confirm the signing strategy (default: fastlane `match`).
