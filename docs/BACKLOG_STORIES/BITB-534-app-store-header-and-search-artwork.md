---
id: BITB-534
status: done
priority: P3
kind: chore
size: XS
created: 2026-12-29
prs: [1551]
follow_ups: [BITB-535]
depends_on: []
---

# BITB-534: App Store Header and Search Results Images

App Store Connect has optional Header and Search Results images for the product page. The owner asked
for both, in the style of the Google Play feature graphic. Listing work for BITB-088; no app change.

## Acceptance criteria

- [x] `ios/app_store_assets/` holds both images in sizes Apple lists, opaque, with the text and the book
      inside Apple's art safe area.
- [x] `scripts/render_app_store_artwork.js` regenerates them; `ios/app_store_assets/README.md` says how,
      and lists the screenshot sizes.
- [x] `scripts/test_app_store_artwork.py` pins size, format and the missing alpha channel.

Uploading them is part of the store listing (BITB-088).

## Follow-ups

- BITB-535: the Google Play listing makes privacy claims that this artwork leaves out.
