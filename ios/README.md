# Vox Quieta iOS

Native SwiftUI iPhone app (BITB-087), mirroring the Android app's layering. The approach, the
delivery plan and the Turnstile feasibility probe are in `docs/ios/`.

**Status: slice 1 of 4.** Only the Foundation-only core package exists. There is no Xcode project
yet (slice 2), no localization generator (slice 3) and no TestFlight lane (slice 4).

## Layout

```text
ios/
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

The Turnstile WKWebView host and the `URLSession` client belong in the app target (slice 2); they
plug into `TurnstileTokenProvider` and `TurnstileCoordinator.perform(_:send:statusCode:)`.

## No verse regex (non-negotiable)

Verse references are detected by the backend and sent as `citations` spans (BITB-086). The iOS
client locates them by literal substring search of the span `text` plus its `occurrence`, never by
offsets and never by a regular expression. `scripts/check_ios_no_verse_regex.sh` fails the build if
any non-test Swift source uses `NSRegularExpression`, `Regex`, `.regularExpression`, or a
chapter:verse regex literal. Do not add a fourth parser (BITB-059).

## Setup

Requires macOS 14+ with Xcode 15+ (Swift 5.9+). The package is Foundation-only, so it also builds
with a Linux Swift toolchain. No Apple account or device is needed for slice 1.

## Build and test

```bash
cd ios/VoxQuietaCore
swift build
swift test

# From the repository root: guard (+ its self-test) and the Swift tests
make ios-test

# Guard only (works without Swift)
bash scripts/check_ios_no_verse_regex.sh
bash scripts/check_ios_no_verse_regex.sh --self-test
```

CI (`.github/workflows/ios-ci.yml`) runs the guard on Linux and `swift build` plus `swift test` on
a macOS runner for every change under `ios/`.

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
