---
id: BITB-387
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-07
depends_on: [BITB-385]
---

# BITB-387: Screen-Level Regression Test That the App Tour Draws Above a Closed Drawer

## Problem

BITB-385 fixed the Android first-run app tour. Before the fix, the tour was composed inside the
`ModalNavigationDrawer` content and step 1 opened the drawer, so the drawer painted over the
explanation bubble. The fix moved `FeatureSpotlight` to a sibling after the drawer inside a
`Box`, and snaps the drawer closed when the tour starts (`ChatScreen.kt`).

`FeatureSpotlightComposeTest` and `SpotlightPlacementTest` cover the overlay itself, but no test
renders `ChatScreen`. Two things are guarded only by code review:

- the overlay is composed **above** the drawer;
- the drawer is **closed** while the tour shows.

`ChatScreen` takes Hilt view models (`hiltViewModel()` defaults), and the only test that renders
it is the emulator test `androidTest/.../MainActivityTest.kt`. There is no JVM/Robolectric
harness for it.

## Acceptance Criteria

- [ ] A test renders the chat screen with the tour not yet seen (`clearTourSeen()`), either an
      instrumented test next to `MainActivityTest` or a Robolectric test with fake view models.
- [ ] It asserts that the `spotlight_bubble` node is displayed and that the drawer content
      (e.g. the drawer's "New chat" item) is not displayed while the tour shows.
- [ ] It asserts that tapping Skip hides the overlay and sets `tour_seen`.
- [ ] The test would fail against the pre-BITB-385 `ChatScreen.kt`.

## Out of Scope

Changes to the tour's behaviour or look.
