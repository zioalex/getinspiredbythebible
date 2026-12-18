---
id: BITB-429
status: todo
priority: P1
kind: feature
milestone: R2
size: XL
created: 2026-12-18
prs: [1444]
follow_ups: []
depends_on: [BITB-087]
---

# BITB-429: iOS Feature Parity with Android and Web

Owner request (2026-12-18, after TestFlight build 61 ran on a real iPhone): "move forward to a
feature parity iPhone app". BITB-087 delivered the vertical slice (streaming chat, Turnstile,
verse sheet, history, settings, TestFlight). This story carries everything that still separates
the iPhone app from Android/web, in slices that each ship as their own PR and TestFlight build.

## Scope confirmed with the owner (2026-12-18)

- All four areas are in scope: localization, feedback + crisis card, chapter reader + verse
  panel, and the Tier 2 extras.
- Order: **localization first**, so every later screen is written with strings in all 11 languages
  from the start.
- Delivery: **one PR per slice**, each separately installable from TestFlight.
- iPhone only. iPad is BITB-428. The App Store listing and review submission stay in BITB-088.

## Where iOS stands (code read 2026-12-18)

Present: streaming chat, Turnstile, citation rendering, verse sheet, conversation history
(SwiftData), settings (language, translation, theme), session limit, offline banner, follow-up
data in the answer trailer. Absent or English only: all strings except English (47 keys,
`Localizable.xcstrings` has `en` only), feedback controls, crisis-resources card (view model
mentions it, no view), chapter reader, verses panel, church finder, contact form, What's New,
About intro, language-switch banner, diagnostics, splash. Android has 298 strings in 11
languages; the web messages live in `frontend/messages/<locale>.json`.

## Non-functional requirements (all slices)

- 11 languages: en, it, de, es, fr, pt, ar, ru, zh, hi, ko. Arabic is right-to-left: layouts use
  leading/trailing, never left/right.
- Accessibility: every new control has a VoiceOver label in the user's language; Dynamic Type up
  to the largest accessibility size does not clip or overlap.
- No fourth verse parser (`scripts/check_ios_no_verse_regex.sh` stays green): verse links come from
  the server `citations` spans.
- No network calls other than the existing API; the app keeps working offline for history.
- Every slice ships tests (Swift package or app target), updates `ios/README.md`, and keeps the CI
  guards green. Nothing that needs Xcode can be run in the authoring sandbox: the `ios-ci.yml`
  macOS jobs are the authoritative gate and a compile error found there is that slice's fix.

## Slices

### Slice P1: localization (was BITB-087 slice 3)

Generate `Localizable.xcstrings` with all 11 languages from the existing Android and web sources.
- [ ] `scripts/generate_ios_strings.py` builds the catalog and is idempotent (second run changes nothing).
- [ ] Every key used in `L10n` exists in all 11 languages; a CI check fails when a key is missing
  in any language (mirrors the Android `translation-validation` job).
- [ ] Parametrized test over the 11 languages loads the catalog and asserts the six core strings
  (chat placeholder, send, stop, new chat, settings, session limit with its number) are non-empty
  and, for the 10 non-English languages, differ from the English text.
- [ ] A language picked in Settings changes the whole UI after relaunch; Arabic renders right to
  left (checked on a TestFlight build).
- [ ] Owner step: switch the phone to two languages (one RTL) and confirm nothing is clipped.

### Slice P2: feedback and crisis card

Mirror `FeedbackControls.kt` / `POST /api/v1/feedback` and `CrisisResourcesCard.kt`.
- [ ] Thumbs up/down under each finished assistant answer; the choice is sent once, shown as
  selected, and survives relaunch for that message.
- [ ] A failed feedback request shows a retry state and never loses the user's selection.
- [ ] When the response carries crisis resources, a card with the localized text and tappable
  phone/web contacts renders above the answer, in all 11 languages.
- [ ] Tests: API request shape, selected-state persistence, crisis card rendering for all 11
  languages.

### Slice P3: chapter reader and verse panel

Mirror `VersesPanel.kt`, `VerseDetailBottomSheet.kt` and `GET /api/v1/scripture/chapter/{book}/{chapter}`.
- [ ] From the verse sheet, "Read chapter" opens a chapter view in the selected translation with
  the cited verse highlighted and scrolled into view; previous/next chapter works.
- [ ] A verses panel lists the semantic and cited verses for an answer, each tappable to the sheet.
- [ ] Translation faithfulness: tests prove a different selected translation changes the text
  (not hardcoded), for at least two translations, across all 11 UI languages for book names.
- [ ] Offline: a chapter already opened is readable without network (cached), otherwise a
  clear offline message.

### Slice P4: Tier 2 extras

Church finder, contact form, What's New, About intro, language-switch banner, follow-up chips,
diagnostic report, splash. **Detailed spec and split into sub-slices are written at the start of
this slice**, because their scope depends on what P1 to P3 teach; the owner picks the order then.
- [ ] Each sub-feature has an Android reference, acceptance criteria and tests before its build.

## Out of scope

iPad (BITB-428), App Store listing, screenshots, review submission and release automation
(BITB-088), push notifications, widgets, Apple sign-in/accounts, any new backend endpoint
(a missing endpoint becomes its own story).

## Owner steps

- [ ] Owner step: after each slice's PR merges, dispatch **iOS TestFlight upload** and try the
  slice on the phone; report problems before the next slice starts.
- [ ] Owner step (P1): check one RTL language on the phone.

## Open questions

- Does the backend already return crisis resources and feedback endpoints in the shape iOS needs?
  Check against `api/` at the start of P2 (a gap becomes its own story).
- Whether the chapter cache lives in SwiftData or a plain file cache (decide in P3's plan).
