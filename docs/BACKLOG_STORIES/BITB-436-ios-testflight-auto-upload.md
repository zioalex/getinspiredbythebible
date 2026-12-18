---
id: BITB-436
status: in-review
priority: P2
kind: chore
size: S
created: 2026-12-18
prs: [1448]
follow_ups: []
depends_on: [BITB-087]
---

# BITB-436: Upload to TestFlight Automatically When the iPhone App Changes

The TestFlight workflow only ran by hand. The owner wants a new build whenever a deployable iPhone
app change lands.

## Requirements

- `ios-testflight.yml` also runs on a push to `main` that changes `ios/App/`, `ios/VoxQuietaCore/`,
  `ios/project.yml`, `ios/Config/` or `ios/Localization/` (tests excluded).
- An automatic run always uploads (never a dry run).
- `[skip testflight]` in the head commit message skips one automatic run.
- Manual dispatch keeps working unchanged.

## Acceptance criteria

- [x] Trigger, path filter, skip guard and `DRY_RUN` expression pinned by tests in `scripts/test_ios_testflight.py`.
- [x] actionlint clean; `ios/README.md` and `AGENTS.md` updated.
- [ ] Owner step: merge, then confirm the first automatic run uploads (needs the Apple secrets and variables to stay configured).
- [ ] Owner step (optional): move the Apple secrets to a GitHub Environment limited to `main`.
