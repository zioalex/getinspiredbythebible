---
id: BITB-385
status: done
priority: P1
kind: fix
size: M
created: 2026-12-07
prs: [1379]
follow_ups: [BITB-387]
depends_on: [BITB-142]
---

# BITB-385: Android App Tour Bubbles Are Hidden by the Drawer and Cover the Icons They Explain

## Bug Report

Owner, 2026-12-07, on the first-run app tour shipped by BITB-142 (`FeatureSpotlight`):

> When it starts, the chat history window is shown but the explanation bubble is hidden.
> All the explanation bubbles are at the top, hiding the icons they try to explain.

Mock-up agreed with the owner before the build:
<https://claude.ai/artifact/QEqpUs9eDuD1VUZEssW9oX> (top board: today; bottom board: the fix).

## Root Causes (verified in code)

1. **The drawer paints over the tour.** `FeatureSpotlight(...)` is composed *inside* the
   `ModalNavigationDrawer` content lambda (`ChatScreen.kt`, "Feature Spotlight overlay"), so the
   drawer sheet and its scrim draw above the caption and above the highlighted menu icon.
2. **The drawer is opened on step 1 and never closed.** `SpotlightTarget.autoOpenDrawer` calls
   `drawerState.open()`; later steps only flip a local `isDrawerOpen` flag.
3. **The caption card is pinned to the top.** `CaptionCard` is a `fillMaxSize()` `Box` whose
   `Card` has no alignment, so it renders at top-start, over the top-bar icons that steps 1–3
   highlight (the KDoc says "bottom center"; the code never aligned it).
4. **The controls bar covers step 4's target.** Skip/Next are pinned 32dp from the bottom, on
   top of the message input that step 4 highlights.
5. **The scrim is not modal.** Taps fall through to the chat screen and system Back is not
   handled while the tour is showing.

## Functional Requirements

- The tour overlay draws above everything on the chat screen, including the drawer and the top
  app bar.
- Step 1 highlights the ☰ menu icon **with the drawer closed** (owner decision). The
  `autoOpenDrawer` behaviour is removed. The drawer is closed if it happens to be open when the
  tour starts.
- Each step shows one **bubble anchored to its target** with an arrow pointing at the target's
  centre:
  - target in the top half of the screen → bubble below it, arrow on top;
  - target in the bottom half → bubble above it, arrow on the bottom.
  - The bubble never overlaps the highlighted hole (hole = target bounds + 8dp padding),
    except in a container too short to fit it (e.g. landscape), where staying on screen wins.
  - The bubble is clamped horizontally inside the screen with a 16dp margin; only the arrow
    slides to stay under the target (arrow clamped away from the rounded corners).
  - Bubble width: screen width − 32dp, capped at 360dp (tablets).
  - Vertical placement respects the system bar insets (edge-to-edge is on).
- The bubble holds: step dots + "Step N of M", a **bold per-step title**, the existing caption,
  and Skip (non-last steps) / Next / Done buttons. The separate bottom controls bar is removed.
- New per-step title strings, translated in all 11 locales: "Your menu", "Bible version",
  "Language", "Ask anything".
- The scrim consumes taps (nothing underneath reacts). System Back = Skip (marks the tour seen).
- Skip/Done/Back keep the BITB-142 contract: `tour_seen = true`, never reappears unless
  re-triggered from Settings.

## Non-Functional Requirements

- **Platforms:** Android only (the web app has no tour).
- **Languages:** all 11 locales get the 4 new title strings; Android `translation-validation`
  must stay green. Arabic (RTL): placement uses window-coordinate bounds, so mirrored icons
  are followed automatically; covered by a test.
- **Accessibility:** buttons ≥ 48dp touch targets; the bubble's text is announced when the step
  changes (`liveRegion = Polite`); title is a heading for TalkBack.
- **Performance:** placement is a pure function, recomputed only when the step or bounds change.

## Acceptance Criteria

- [x] Step 1 starts with the drawer closed; the bubble sits below the ☰ icon and is fully
      visible.
- [x] Steps 1–3 bubbles sit below the top bar and do not overlap their highlighted icon.
- [x] Step 4's bubble sits above the message input; no control overlaps the input.
- [x] The bubble stays inside the screen on a narrow phone, a tablet width, and in RTL.
- [x] Each bubble shows the localized title + caption; all 11 locales have the 4 new strings.
- [x] Taps on the scrim do nothing; Back skips the tour and sets `tour_seen`.
- [x] Unit tests cover the placement function (top/bottom flip, left/right clamping, arrow
      clamping, tablet max width, RTL-mirrored target, inset handling).
- [x] Compose tests cover: bubble shows title + caption, controls inside the bubble, Back
      completes the tour, scrim does not pass taps through.
- [x] Android unit, Compose and lint CI jobs green.

## Out of Scope

- A web version of the tour.
- New tour steps or new caption copy (only the titles are new).
- Animations beyond what Compose gives for free.

## Open Questions

None. Owner decided: drawer stays closed on step 1; add per-step titles; build the mock-up
as drawn.

## Follow-ups

- BITB-387: screen-level regression test that the tour draws above a closed drawer (no
  `ChatScreen` Compose harness exists today).
