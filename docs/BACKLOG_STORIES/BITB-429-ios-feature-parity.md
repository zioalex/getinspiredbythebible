---
id: BITB-429
status: done
priority: P1
kind: feature
milestone: R2
size: XL
created: 2026-12-18
prs: [1444, 1445, 1446, 1447, 1557, 1568]
follow_ups: [BITB-430, BITB-431, BITB-432, BITB-433, BITB-435]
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

**Status (2026-12-18): built on `claude/ios-p1-localization`, in review.** The generator, its tests,
the 11-language catalog, runtime switching and the Settings picker are written; Swift was not
compiled in the authoring sandbox, so the `ios-ci.yml` macOS jobs are the gate. Authored
translations are machine-drafted and need native review (BITB-430). Addendum applied: 39 of 40
strings now use Android's exact English text and translations; only `chat.a11y.you` is authored;
the configuration error screen shows the generic error text (setting names in `#if DEBUG` only).

Generate `Localizable.xcstrings` with all 11 languages from the existing Android and web sources.
- [x] `scripts/generate_ios_strings.py` builds the catalog and is idempotent (second run changes nothing).
- [x] Every key used in `L10n` exists in all 11 languages; a CI check fails when a key is missing
  in any language (mirrors the Android `translation-validation` job).
- [x] Parametrized test over the 11 languages loads the catalog and asserts the six core strings
  (chat placeholder, send, stop, new chat, settings, session limit with its number) are non-empty
  and, for the 10 non-English languages, differ from the English text.
- [x] A language picked in Settings changes the whole UI after relaunch; Arabic renders right to
  left (checked on a TestFlight build). (owner confirmed 2026-12-29)
- [x] Owner step: switch the phone to two languages (one RTL) and confirm nothing is clipped. (owner confirmed 2026-12-29)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).

## Slice P1 plan (Plan stage, 2026-12-18)

Findings from the code read:
- `L10n` (`ios/App/VoxQuieta/Presentation/Support/Strings.swift`) holds 47 keys, each
  `String(localized:defaultValue:)`; `Localizable.xcstrings` carries `en` only. Format arguments
  are `%lld` / `%@` in the catalog.
- `AppPreferences` already stores an explicit UI language (`language_override`,
  `setLanguageCode`) but no Settings screen sets it, and `L10n` follows the device language only.
  So P1 also needs the picker and runtime language switching, otherwise the acceptance criterion
  "a language picked in Settings changes the whole UI" cannot hold.
- Android has 11 `values*/strings.xml`; many iOS strings have an Android string with identical
  English (e.g. conversations title, settings title, version, privacy, terms, about, light/dark,
  verification and generic errors, session limit). The rest are iOS-only wording.

Changes:
1. `scripts/generate_ios_strings.py` (stdlib): reads the `L10n` keys and English defaults from
   `Strings.swift`, takes the 10 non-English translations from Android `values-<lang>/strings.xml`
   when an Android string has exactly the same English text (placeholders converted `%1$d` ->
   `%lld`, `%s` -> `%@`, XML unescaped), otherwise from the committed
   `ios/Localization/ios_translations.json` (authored, keyed by iOS key, 10 languages each; machine
   drafted, flagged for native review in a follow-up story). Writes `Localizable.xcstrings`
   deterministically (sorted keys, stable formatting). `--check` exits 1 when the committed
   catalog differs from what would be generated, or any key lacks any of the 11 languages, or a
   translation's placeholders differ from English.
2. `ios/Localization/ios_translations.json`: authored translations for every key without an
   identical Android English string, all 10 languages. `ios/Localization/README` is not needed:
   document in `ios/README.md`.
3. Runtime language: `L10n` resolves strings through a language bundle
   (`Bundle` for `<code>.lproj`, falling back to English) held in one small type
   (`LocalizedBundle`) that follows `AppPreferences.languageCode`; `RootView` applies
   `.id(languageCode)`, `.environment(\.locale)` and `.environment(\.layoutDirection)` (right to
   left for `ar`) so the whole UI re-renders when the language changes.
4. Settings: a language section listing the 11 languages by their own names (English, Italiano,
   Deutsch, Español, Français, Português, العربية, Русский, 中文, हिन्दी, 한국어) plus
   "System default"; the choice calls `AppPreferences.setLanguageCode` (which already aligns the
   per-language translation preference). New strings for this section go through the same
   generator.
5. `ios/project.yml`: `CFBundleLocalizations` with the 11 codes so the system offers them in the
   app's own iOS Settings screen and device-language following works.
6. CI: `ios-ci.yml` (Ubuntu job) runs `python3 scripts/generate_ios_strings.py --check`; path
   filters include the script, `ios/Localization/**`, Android `values*/strings.xml`.
7. Docs: `ios/README.md` (how to add a string and regenerate), AGENTS.md iOS CI line.

Tests:
- `scripts/test_generate_ios_strings.py`: parametrized over the 11 languages: every key present;
  core six strings non-empty and, for the 10 non-English languages, different from English;
  session-limit string keeps exactly one `%lld`; generation is idempotent; `--check` fails on a
  deleted translation, a changed placeholder and a stale catalog; Android-sourced keys really come
  from Android (spot check by language).
- XCTest `LocalizationTests`: loads the catalog from the app bundle and asserts all 69 keys (40 after the P1 Android wording alignment, 69 with the P2 feedback and crisis text) x 11
  languages; `LocalizedBundle` returns the Arabic/Chinese string for `ar`/`zh` and English fallback
  for an unknown code; `AppPreferences.setLanguageCode` changes what `L10n` returns; layout
  direction helper returns right-to-left only for `ar`.

Verification: `make test-scripts` (new python tests run here), the generator `--check`, actionlint
and the `ios-ci.yml` macOS jobs (Swift cannot be built in the authoring sandbox; those jobs are the
gate and a compile error found there is a P1 fix). Owner step stays: look at one RTL language on the
phone after the TestFlight build.

### Slice P1 addendum: one wording for both apps (owner request 2026-12-18)

The owner asked that the iPhone app use the Android wording wherever a string means the same
thing, and carry no iPhone-specific technical text. Plan (keys stay, English text changes):
- Every iOS string with an Android counterpart takes Android's exact English text, so the existing
  exact-match rule in `generate_ios_strings.py` then reuses the reviewed Android translations.
  Mapping to apply (iOS key -> Android string): `chat.placeholder` -> `chat_input_hint`,
  `chat.welcome.title` -> `welcome_title`, `chat.welcome.body` -> `welcome_subtitle`,
  `chat.break.newSession` -> `action_start_new_session`, `chat.responseStopped` ->
  `chat_interrupted_note`, `common.delete` -> `action_delete_conversation`, `conversations.empty` ->
  `conversations_empty_headline`, `error.offline` -> `error_network`, `error.server` ->
  `error_server`, `error.verification` -> `error_verification`, `offline.banner` -> `offline_notice`,
  `settings.theme` -> `settings_theme_title`, `settings.theme.system` -> `settings_theme_system`,
  `settings.translation` -> `translation_picker_title`, `settings.translation.default` ->
  `translation_auto`, `verse.retry` -> `action_retry`, and `error.notConfigured`,
  `settings.translation.loadFailed`, `verse.failed` -> `error_generic`.
- For the remaining iOS-only strings (`chat.thinking`, `chat.a11y.you`, `chat.a11y.verseHint`,
  `chat.break.title`, `settings.language.device`, `error.rateLimited`, `verse.loading`) search all
  Android resources (content descriptions and other files too) for an equivalent and reuse it;
  where none exists, drop the string if the UI works without it (`chat.break.title`: the session
  limit message already says it), else keep it and list it in the report.
- The configuration error screen (`config.error.*`) is developer-facing: release builds are always
  configured (the TestFlight workflow checks it). The release UI shows only the generic error text;
  the names of the missing settings appear in `#if DEBUG` builds only, as plain text outside the
  string catalog. Tests update accordingly.
- Update Swift and XCTest expectations that assert the old English text; `--check` and the catalog
  tests keep passing; the number of authored translations in `ios_translations.json` drops to the
  strings that really have no Android counterpart (the README and BITB-430 are updated to match).

### Slice P2: feedback and crisis card

Mirror `FeedbackControls.kt` / `POST /api/v1/feedback` and `CrisisResourcesCard.kt`.
- [x] Thumbs up/down under each finished assistant answer; the choice is sent once, shown as
  selected, and survives relaunch for that message. (10 s rethink window, Undo, comment, reason
  chips, maintainer notice, locked + "Thanks" once recorded.)
- [x] A failed feedback request shows a retry state and never loses the user's selection.
- [x] When the response carries crisis resources, a card with the localized text and tappable
  phone/web contacts renders above the answer, in all 11 languages.
- [x] Tests: API request shape, selected-state persistence, crisis card rendering for all 11
  languages. (Plus the OpenAPI contract test `scripts/test_ios_parity_contract.py`: it parses the
  Swift request bodies and checks every key, value and length limit against
  `docs/parity/openapi.json`.)
- [x] Owner step: after the TestFlight build, rate one answer (wait 10 s, check "Thanks" and that
  the thumbs stay locked after relaunch) and send a crisis-style message to see the card and a
  Call button (the dialer opens; do not place the call).

### Slice P2 plan (resolved 2026-12-18)

Decisions (owner: "the app shouldn't have any special iPhone behaviour"): P2 mirrors Android in full,
not the simplified bullets above.

- **Feedback = Android `FeedbackControls.kt` behaviour (BITB-042):** tapping a thumb starts a 10 s
  rethink window (constant `feedbackRethinkSeconds = 10`) with an Undo and a progress bar; the
  rating is sent when it elapses. Opening the optional comment pauses the countdown and shows an
  explicit Send, so exactly one request is sent per rating. Thumbs-down also offers the five reason
  chips (inaccurate, unhelpful, wrong_verse, tone, other) and the maintainer-sharing notice. Once
  recorded the controls lock and show "Thanks".
- **Request body = the post-BITB-398 shape (PR 1413, open):** `message_id`, `rating`, `user_message`,
  `assistant_response`, optional `comment`, `reason` (negative only), plus `verses_cited`,
  `model_used`, `response_time_ms`, `session_id`. Field names are asserted against
  `docs/parity/openapi.json` by a test (the OpenAPI contract check).
- **Persistence:** the recorded rating is stored on the message in SwiftData (optional property, so
  the existing store migrates lightly) and survives relaunch. A failed send leaves the selection
  unlocked and shows a retry state; the choice is never lost.
- **Crisis card = Android `CrisisResourcesCard.kt` (BITB-255):** the chat request flips
  `supports_crisis_card` to true; the completion event's `crisis_resources` renders as a card above
  the answer: heading, emergency number (Call), each line with Call / Text / website, "More helplines
  worldwide", and the "Not in X? Choose your country" picker, which calls the crisis-resources
  endpoint with the picked country and uses it for the next message. Calls use `tel:` and `sms:`
  URLs through the system (no permission); numbers are normalised like Android's `dialableNumber`.
  Safety rule: if the card payload is missing or empty the server text still shows (never a blank
  answer). The model `CrisisResources.swift` already exists in VoxQuietaCore.
- **Strings:** every new string maps to an existing Android key (`crisis_*` and `feedback_*` and the two
  thumb labels); no new authored text. The generator's mapped list and the catalog grow; CI keeps
  the 11 locales complete.
- **Parity registry:** rows `message-feedback`, `feedback-rethink` and the crisis row move to
  `synced` with evidence in the same PR; `chat-stream-sse` note updated.
- **Out of scope (own stories if needed):** the contact form (P4), copy/share buttons next to the
  thumbs.

### Slice P3: chapter reader and verse panel

Mirror `VersesPanel.kt`, `VerseDetailBottomSheet.kt` and `GET /api/v1/scripture/chapter/{book}/{chapter}`.

- [x] Opening a citation shows the chapter in the selected translation with the cited verse(s)
  highlighted and the scroll target computed and tested (no "Read chapter" button: Android has
  none, the chapter loads on open; the whole cited range is highlighted). The real on-device scroll
  is the owner step below.
- [x] moved to BITB-435: Previous/next chapter works (not on Android or web either).
- [x] A verses panel lists the cited and the related verses for the conversation, each tappable to
  the chapter reader. ("Cited" is the server's resolved verses, not a client regex.)
- [x] Translation faithfulness: tests prove a different selected translation changes the text
  (not hardcoded), for two translations, and the chapter call carries the English book name for
  localized citations in all 11 UI languages.
- [x] Offline: a chapter already opened is readable without network (cached as files, 100 chapters,
  oldest read removed first); otherwise the Android network error text shows. The same cache on web
  and Android: BITB-435.
- [x] Owner step: after the TestFlight build, ask the cry-for-help question again, tap the Psalm
  citation, check that the cited verse is scrolled into view and that the verse after it is in the chapter list, then open the verses panel
  (book button, top right), and open one chapter in airplane mode after having read it online.

### Slice P3 plan (resolved 2026-12-18)

Trigger: owner feedback on TestFlight (cry-for-help answer cited Psalm 40:12 alone; on Android the
verse sheet opens the whole chapter, so verse 13 is one scroll away; the iPhone sheet fetched the
chapter but showed only the cited verse). P3 mirrors Android `VerseDetailBottomSheet.kt` and
`VersesPanel.kt`; the original "Read chapter" button is dropped because Android has none: the
chapter loads automatically.

- **Verse sheet = chapter reader:** opening a citation loads the chapter in the user's selected
  translation (same `GET .../scripture/chapter/{book}/{chapter}` call as today) and shows header
  (localized book + chapter + translation chip), the cited verse text in a highlighted quote (not
  for placeholder text), and the whole chapter as a list with the cited verse(s) highlighted and
  scrolled into view (the whole cited range, not only the first verse as Android does). Error
  state with a Retry button labelled with the Android string `read_full_chapter`.
- **Verses panel:** a toolbar button (Android string `action_open_verses_panel`) opens a sheet
  titled `verses_panel_title` with the `verses_filter_referenced` ("Cited") and
  `verses_filter_all_related` ("All Related (%d)") segments; each row opens the chapter sheet;
  empty text `verses_panel_empty`. Deviation from Android that keeps the no-regex rule (BITB-087,
  `check_ios_no_verse_regex.sh`): "Cited" is the server's structured `resolved_verses`, never a
  client regex over the answer text; "All Related" is `scripture_context.verses` unioned with the
  cited ones, de-duplicated by book/chapter/verse. Both lists are stored on the finished
  assistant message (SwiftData optional JSON, so old rows migrate and simply show an empty panel).
- **Offline:** a chapter that was opened is cached as a plain JSON file under the Caches
  directory (injectable directory for tests; keyed by translation + book + chapter; capped at 100
  chapters, oldest-read evicted). Network failure with a cache hit shows the cached chapter;
  without one it shows the Android `error_network` text. SwiftData is not used for this.
- **Dropped from the original bullets (not on Android, would need authored text):** previous/next
  chapter buttons. Filed with the offline cache as one follow-up for all clients.
- **Strings:** only existing Android keys (listed above plus `error_network` / `error_generic`);
  no authored text. Catalog and mapped-key tests grow; generator needs no change.
- **Parity registry:** rows `verses-panel` and `chapter-reading` (whatever the registry calls
  them) become `synced` with evidence in the same PR.
- **Tests:** chapter fetch uses the selected translation (two translations give different text,
  nothing hardcoded); localized book names in all 11 languages reach the chapter call as the
  English book name the citation carries; whole cited range highlighted incl. a range and a
  single verse at chapter end; cache hit/miss/eviction/offline; panel filters and de-dupe; old
  stored message without the new fields loads; all 11 languages for every new string.

### Slice P4: Tier 2 extras

Church finder, contact form, What's New, About intro, language-switch banner, follow-up chips,
diagnostic report, splash. **Detailed spec and split into sub-slices are written at the start of
this slice**, because their scope depends on what P1 to P3 teach; the owner picks the order then.
- [x] Each sub-feature has an Android reference, acceptance criteria and tests before its build. (BITB-437, 438, 439, 444)

## Follow-ups

- BITB-435: previous/next chapter in the chapter reader and the offline chapter cache on web and
  Android (iOS has the cache since P3).
- BITB-433: Android and web drop a malformed `crisis_resources` event (no helpline); iOS shows the
  112 fallback card. Bring all clients to the same behaviour.

## Out of scope

iPad (BITB-428), App Store listing, screenshots, review submission and release automation
(BITB-088), push notifications, widgets, Apple sign-in/accounts, any new backend endpoint
(a missing endpoint becomes its own story).

## Owner steps

- [x] Owner step: after each slice's PR merges, dispatch **iOS TestFlight upload** and try the
  slice on the phone; report problems before the next slice starts.
- [x] Owner step (P1): check one RTL language on the phone. (owner checked Arabic in the chip and church finder checks, 2026-12-29)

## Open questions

- Does the backend already return crisis resources and feedback endpoints in the shape iOS needs?
  Resolved (P2): yes. `api/feedback/models.py` has the BITB-398 fields and the crisis-resources
  endpoint exists.
- Whether the chapter cache lives in SwiftData or a plain file cache (decide in P3's plan).

Owner confirmed 2026-12-29 on the TestFlight build.
