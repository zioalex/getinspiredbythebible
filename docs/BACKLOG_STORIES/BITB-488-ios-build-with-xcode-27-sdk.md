---
id: BITB-488
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-18
prs: [1505]
depends_on: [BITB-087]
---

# BITB-488: Build the iOS App with the Xcode 27 SDK Before April 2027 (ITMS-90725)

App Store Connect warned (ITMS-90725) that build 61 was built with the iOS 26.2 SDK. From April 2027
uploads must use the iOS 27 SDK or later, which means Xcode 27 or later. Later uploads are rejected,
which would block TestFlight and releases. The warning is only informational today.

## Where it bites

- `.github/workflows/ios-testflight.yml` selects the newest Xcode installed on the `macos-15-intel`
  runner, so it only moves to Xcode 27 if the runner image has it. The workflow also has an optional
  `xcode_version` input (empty means highest installed).
- `.github/workflows/ios-ci.yml` (`core-tests`, `app-tests`) uses the same runner label.
- Related risk: GitHub's Intel macOS runners are being phased out in 2027, and Xcode 27 may support
  only Apple-silicon macOS runners. The runner label in both workflows may need to change to an
  Apple-silicon runner.

## Acceptance Criteria

- [ ] Check when GitHub-hosted runners offer Xcode 27, and on which runner labels.
- [ ] Move both iOS workflows (`ios-testflight.yml`, `ios-ci.yml`) to a runner and Xcode that
      provide the iOS 27 SDK.
- [ ] Fix any build errors or deprecations from the new SDK.
- [ ] A TestFlight upload built with the iOS 27 SDK passes validation.
- [ ] `ios/README.md` names the minimum SDK and where to look for Apple's deadline.
- [ ] Owner step: look at the ITMS-90725 email and the Apple developer news for the exact date.

## Owner action

Read the ITMS-90725 email and Apple's developer news for the exact cut-off date, then note it on this
story. Dispatching `ios-testflight.yml` for the final validation upload is also an owner step.
