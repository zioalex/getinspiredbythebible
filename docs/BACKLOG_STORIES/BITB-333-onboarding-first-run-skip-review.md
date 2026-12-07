---
id: BITB-333
status: cancelled
priority: P3
kind: fix
size: XS
created: 2026-11-16
---

# BITB-333: First-Run Setup Screen Can Be Skipped by Swiping and Tapping Skip

Cancelled 2026-11-16: the screen is the optional feature tour (`FeatureSpotlight`, with a Skip button by design); owner confirmed skipping is intended.

**Reported by:** a family member via the owner, 2026-11-16 (no screenshot yet).

## Problem

After install, a configuration-like page appears; the user bypassed it by swiping right and
tapping Skip/Next. Unclear whether this is the intended skippable intro (`AboutIntroBottomSheet`
/ `FeatureSpotlight` / `WhatsNewBottomSheet`) or a required step that should not be skippable.

## Next step

Owner to confirm which screen and whether skipping is intended; if intended, cancel this story.

## Acceptance criteria

- [ ] Screen identified; intended behaviour decided and tested, or story cancelled.
