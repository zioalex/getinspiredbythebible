---
id: BITB-447
status: in-progress
priority: P1
kind: fix
milestone: R2
size: XS
created: 2026-12-19
prs: [1455]
follow_ups: []
depends_on: [BITB-437]
---

# BITB-447: iPhone App Icon Is the Old Design, Not the Android Icon

The owner noticed that the iPhone home-screen icon (a flat brown tile with light rays above an open book)
is an older design than the Android launcher icon (an open Bible with a cross and golden light).

## Fix

- `ios/App/VoxQuieta/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png` is now the Android/web
  app icon artwork (`frontend/public/app-icon.png`, identical to the Play Store icon), scaled to 1024 x 1024.
  The source is full-bleed opaque RGB, so no corner or alpha fix-up is needed; iOS applies its own mask.
- `scripts/test_ios_app_icon.py` pins the asset: 1024 x 1024, RGB without an alpha channel (App Store
  Connect rejects an icon with alpha), and referenced by `Contents.json`.

## Acceptance criteria

- [x] The iPhone icon uses the same artwork as the Android launcher icon.
- [x] A test pins the size and the missing alpha channel.
- [ ] Owner step: install the TestFlight build produced by this merge and compare the home-screen icon with Android.
      iOS caches the icon, so delete the old app first if it still shows the previous design.

## Notes

The 512 px source is scaled up to 1024 px. If the owner has a 1024 px master, replace the file and the test still holds.
