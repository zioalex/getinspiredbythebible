# Vox Quieta iOS

Native SwiftUI iPhone and iPad app (BITB-087, BITB-428), mirroring the Android app's layering. The approach, the
delivery plan and the Turnstile feasibility probe are in `docs/ios/`.

**Status: slices 1, 2 and 4 written (slice 2 merged; its macOS app job passes in `ios-ci.yml`).**
The Foundation-only core package (slice 1) and the SwiftUI app shell (slice 2: streaming chat,
citation links, verse sheet, SwiftData history, settings, session limit, offline banner, Turnstile
WKWebView host) are merged and compiled by CI. Localization (BITB-429 slice P1) adds the 11 UI
languages, a generated string catalog and a language picker in Settings. Slice P2 adds message
feedback (thumbs with a 10 s rethink window) and the crisis resources card. Slice P3 turns the verse
sheet into a chapter reader and adds the verses panel. The TestFlight lane (slice 4, `.github/workflows/ios-testflight.yml`)
was written without Xcode or an Apple account and is unproven until its first dispatch.

## Layout

```text
ios/
  project.yml               XcodeGen spec: app VoxQuieta (iPhone and iPad, iOS 17) + VoxQuietaTests
  Config/                   Base/Debug/Release.xcconfig: empty API_BASE_URL, TURNSTILE_SITE_KEY,
                              FRONTEND_URL placeholders (+ optional git-ignored Local.xcconfig)
  App/VoxQuieta/            App target sources (SwiftUI, Observation, SwiftData)
    Config/                 AppConfig: reads the VQ_* Info.plist keys, reports missing settings
    Domain/                 ChatMessage, ConversationSummary, VerseTarget, Feedback (rating, reason)
    Data/Remote/            APIEndpoint, APIClient (URLSession + TurnstileCoordinator), HTTPTransport
    Data/Diagnostics/       DiagnosticLog (bounded, redacted in-memory event log), DiagnosticReport (BITB-439)
    Data/Local/             SwiftData StoredConversation/StoredMessage + ConversationStore
    Data/Prefs/             UserDefaults-backed translation, theme, session counter (BITB-023; expires after 1h, BITB-471)
    Security/               TurnstileWebController (hidden WKWebView) + widget page
    Presentation/           @Observable view models, SwiftUI views, MessageText (citation links, quotes)
    Presentation/Theme/     Theme.swift: Android palette (light/dark), fonts, view modifiers (BITB-437)
    Resources/              Localizable.xcstrings (generated, 11 languages)
  App/VoxQuietaTests/       XCTest unit tests for the app target
  app_store_assets/         App Store header/search images + screenshot sizes (BITB-534, not in the app)
  VoxQuietaCore/            Swift package: pure Foundation, no UIKit/SwiftUI/WebKit
    Package.swift           swift-tools-version 5.9, iOS 17 + macOS 14
    Sources/VoxQuietaCore/
      Models.swift          Verse, Correction, CitationSpan
      CrisisResources.swift crisis_resources payload
      CrisisContact.swift   tel:/sms:/web addresses for the crisis card, dialableNumber (= Android)
      ChatRequest.swift     POST body (snake_case keys)
      StreamEvents.swift    metadata / content / completion / crisis / error events
      SSEParser.swift       line parser + AsyncSequence adapter (mirrors EventSourceParser.kt)
      TurnstileCoordinator.swift  POST-only, single-use, 403 retry once, fail open
      TurnstileTokenStore.swift   token holder with injectable sleep (host feeds it tokens)
      CitationRenderer.swift      message + server citation spans -> text/citation segments
      QuoteScanner.swift          hand-written scanner for quoted text (BITB-437, no regex)
      StarterPrompts.swift        picks the four welcome-screen chips from the 100 prompts
    Tests/VoxQuietaCoreTests/     XCTest suite
```

The app target's Turnstile WKWebView host and `URLSession` client plug into
`TurnstileTokenProvider` and `TurnstileCoordinator.perform(_:send:statusCode:)`.

## Configuration (placeholders, never literals)

The API base address, the Turnstile site key and the web app address are build settings read from
`Config/*.xcconfig` and exposed to the app through Info.plist (`VQ_API_BASE_URL`,
`VQ_TURNSTILE_SITE_KEY`, `VQ_FRONTEND_URL`). They are **empty in the repository**: the app builds and
the unit tests pass, and the app shows an in-app "App not configured" screen instead of calling the
network. Put real values in `ios/Config/Local.xcconfig` (git-ignored, included automatically by
Debug and Release) or let CI inject them for release builds (the TestFlight workflow, slice 4). In an xcconfig a double
slash starts a comment, so write an address as the scheme, a colon, a slash, `$()`, a slash, then
the host. Never write an address or key in a Swift source.

## No verse regex (non-negotiable)

Verse references are detected by the backend and sent as `citations` spans (BITB-086). The iOS
client locates them by the span's UTF-16 `start` / `end` offsets when the message holds the span
`text` there, otherwise by literal substring search of `text` plus its `occurrence` (BITB-422), and
never by a regular expression. `scripts/check_ios_no_verse_regex.sh` fails the build if
any non-test Swift source uses `NSRegularExpression`, `Regex`, `.regularExpression`, or a
chapter:verse regex literal. Do not add a fourth parser (BITB-059). The scan covers the app target
(`ios/App/VoxQuieta`) and skips test directories (`Tests/`, `*Tests/`).

## Setup

The core package needs only a Swift 5.9+ toolchain (it is Foundation-only, so it also builds on
Linux). The app target needs a Mac with Xcode 16+ and XcodeGen:

```bash
brew install xcodegen
cd ios && xcodegen generate     # writes VoxQuieta.xcodeproj (git-ignored)
open VoxQuieta.xcodeproj        # run on a simulator; unconfigured builds show the config screen
```

To run against a real server, create `ios/Config/Local.xcconfig` with `API_BASE_URL`,
`TURNSTILE_SITE_KEY` and `FRONTEND_URL`, then regenerate and rebuild. No Apple account or device
is needed for the simulator and the unit tests.

## Strings and languages (BITB-429 slice P1)

`Resources/Localizable.xcstrings` is **generated, never edited by hand**. The keys and English
defaults live in `Presentation/Support/Strings.swift` (`L10n`); the other 10 languages come from:

1. the Android `values-<lang>/strings.xml` string whose English text is identical (placeholders
   converted: `%1$d` becomes `%lld`, `%s` becomes `%@`), else
2. `ios/Localization/ios_translations.json`: translations authored for iOS-only wording, keyed by
   the iOS key, one entry per language. They are machine-drafted and need native-speaker review.

**One wording for both apps.** Whenever a string means the same thing on Android, the iOS default
in `Strings.swift` is Android's exact English text, so the reviewed Android translations are reused
and the two apps read the same. Today 260 of the 285 keys come from Android (the feedback, crisis and verses text of slices P2 and P3, the 100 welcome-screen starter prompts of BITB-437, the intro, What's New and tour text of BITB-444 and the church finder, contact form and bug report text of BITB-439 included);
the 25 authored ones (Android has no twin) are `chat.a11y.you`, the VoiceOver label for the user's own messages, five `diagnostic.*` strings of the report preview and Copy button, eight iPad layout strings (BITB-428) and the eleven strings of the AI permission sheet and switch (BITB-531). The app carries no
developer-facing text in the catalog: the configuration error screen shows the generic error text,
and the names of missing build settings appear in `#if DEBUG` builds only, as plain text.

**Android coupling.** A translation fix in an Android `values-<lang>/strings.xml` whose English text
is also an iOS string changes the iOS catalog too, so the committed catalog becomes stale and the
`string-catalog` job in `ios-ci.yml` fails on that Android PR. Run
`python3 scripts/generate_ios_strings.py` and commit the regenerated
`Localizable.xcstrings` with the Android change. `ios-ci.yml` (including its macOS jobs) also runs
on Android string edits for this reason.

To add or change a string:

```bash
# 1. add `static var x: String { tr(localized: "area.key", defaultValue: "English text") }` to
#    L10n (use %lld / %@ for arguments and String(format:) at the call site)
# 2. first look for the same meaning in android/app/src/main/res/values/strings.xml and copy its
#    exact English text; only if Android has none, add "area.key" with all 10 languages
#    (it de es fr pt ar ru zh hi ko) to ios/Localization/ios_translations.json
python3 scripts/generate_ios_strings.py            # rewrites the catalog (idempotent)
python3 scripts/generate_ios_strings.py --check    # what CI runs: stale catalog, missing
                                                   # language or changed placeholder -> exit 1
python3 -m pytest scripts/test_generate_ios_strings.py -q
```

At runtime `L10n` resolves through `LocalizedBundle` (selected language's `<code>.lproj`, then
English, then the default in code). `AppPreferences.setLanguageCode` (Settings picks one of the 11
native language names, or "System default") switches it; `RootView` re-renders the whole UI with
the new locale. The Settings picker, the header language sheet and the banner's Switch all start a new chat when the
language in effect changes, cancelling a streaming answer (its partial text stays in the old conversation); choosing
the language already in use does nothing (`ChatViewModel.selectLanguage`, BITB-445). Arabic gets a right-to-left layout direction. `CFBundleLocalizations` in
`project.yml` lists the 11 codes.

## Feedback and crisis card (BITB-429 slice P2)

Both follow Android, including every string (Android `feedback_*`, `action_feedback_*`,
`crisis_*` keys, so there is no iOS-only wording).

- **Feedback** (`FeedbackViewModel`, `FeedbackControlsView`): a thumb starts a 10 s rethink window
  (`feedbackRethinkSeconds`) with Undo and a progress bar; the rating is sent when it elapses.
  Opening the comment pauses the countdown and leaves an explicit Send, so one rating is one
  request. Thumbs-down shows the maintainer notice and five reason chips. A recorded rating locks
  the thumbs and is stored on the message (`StoredMessage.feedbackRating`, an optional property so
  an existing store migrates), so it survives a relaunch. A failed send keeps the choice, the
  reason and the text and shows Retry. The thumbs appear only under a finished reply that has a
  server message id. The body is the post-BITB-398 shape (`verses_cited`, `model_used`,
  `response_time_ms`, `session_id`).
- **Crisis card** (`CrisisCardModel`, `CrisisCardView`): the chat request sets
  `supports_crisis_card` and sends `region` (device country, or the country picked in the card with
  `region_override`). The `crisis_resources` event renders above the answer; Call / Text / website
  buttons open `tel:`, `sms:` and the browser through the system (no permission, nothing is dialled
  without a confirmation). `CrisisContact.dialableNumber` strips the same characters as Android's.
  "Not in X? Choose your country" POSTs to `/api/v1/crisis-resources` and stores the pick for the
  next message. The reply text always shows: an empty or missing card never blanks the answer, and
  an empty card still offers the fallback emergency number, and the heading is announced to
  VoiceOver. A missing or malformed `crisis_resources` payload becomes an empty card: this is
  deliberate iOS behaviour, safer than Android and web, which drop such an event and show no
  helpline (BITB-433 aligns them). iOS also sends the BITB-398 feedback fields ahead of Android and
  web until PR 1413 merges.
- **Contract check:** `scripts/test_ios_parity_contract.py` (Linux, `openapi-contract` job in
  `ios-ci.yml`) parses the Swift request bodies and fails when a field name, value or length limit
  is not in `docs/parity/openapi.json`.

## Chapter reader and verses panel (BITB-429 slice P3)

Both follow Android (`VerseDetailBottomSheet.kt`, `VersesPanel.kt`), with the Android strings
(`read_full_chapter`, `action_open_verses_panel`, `verses_*`, `error_network`).

- **Chapter reader** (`VerseSheet`, `VerseSheetViewModel`): tapping a citation opens the whole chapter
  in the user's selected translation (`GET /api/v1/scripture/chapter/{book}/{chapter}`, called with the
  English book name the citation carries, so a localized book name works in all 11 languages). Header:
  localized book + chapter + a translation chip; below it the cited text in a highlighted quote (not
  shown for empty or placeholder text) and the chapter list with the whole cited range highlighted and
  scrolled into view (Android highlights only the first verse). States: loading, loaded, failed with a
  "Read full chapter" retry button; offline shows the Android `error_network` text.
- **Offline chapters** (`ChapterCache`): every chapter shown is written as one JSON file under the Caches
  directory (`chapters/`), keyed by translation + English book + chapter, capped at 100 files with the
  least recently read removed first. A failed request with a cached copy shows it; without one it shows
  the error. Plain files, not SwiftData: the text is disposable. Previous/next chapter and the same
  cache on web and Android are BITB-435.
- **Verses panel** (`VersesPanelView`, `VersesPanelLists`): the toolbar verses button (shown once there are related verses) opens "Related Verses"
  with a "Cited" / "All Related (N)" segmented control; a row opens the chapter reader. Deliberate
  difference from Android (no verse parser on iOS): "Cited" is the server's structured `resolved_verses`
  of the conversation's replies, never a scan of the answer text; "All Related" is `scripture_context`
  verses plus the cited ones, de-duplicated by book/chapter/verse in order of first appearance. Both
  lists are stored on each finished reply (`StoredMessage.resolvedVersesJSON` / `contextVersesJSON`,
  optional so an existing store migrates) and the panel is re-derived from the loaded messages; a reply
  saved before P3 contributes nothing.

## Look and feel (BITB-437, slice P4a)

The iPhone app follows the Android app visually; Android is the reference.

- **Theme** (`Presentation/Theme/Theme.swift`): `ThemePalette.light` / `.dark` hold Android's `Theme.kt`
  colours (parchment background, brown accent, amber verse links; the dark palette is copied exactly,
  including Android's light-blue accent). `Theme.primary` and friends are dynamic colours that follow the
  light or dark appearance, so the in-app system/light/dark setting (applied with `preferredColorScheme` at
  the root) keeps working. Welcome heading and quoted scripture use the serif design; the rest is the system
  font, so Dynamic Type scales everything. The `AccentColor` asset carries the same accent for system controls.
  `scripts/test_ios_theme_parity.py` reads the hex values from `Theme.swift` and `Theme.kt` and fails on drift
  (`python3 -m pytest scripts/test_ios_theme_parity.py`); it runs in the `theme-parity` job of `ios-ci.yml`.
- **Welcome screen**: tan book icon, serif heading, and four starter-question chips in a two-column grid, picked
  at random from the 100 prompts (`chat.prompt.1` to `chat.prompt.100`, Android `prompt_suggestion_*`, all 11
  languages) by `StarterPrompts.choose` with an injectable random generator. Tapping a chip sends it through
  `ChatViewModel.sendPrompt`.
- **Header** (BITB-446): all trailing buttons sit in ONE `ToolbarItem` (`HeaderButtons.trailing`, order pinned by a test),
  so the system cannot fold them into an inert "..." overflow on a narrow iPhone. History, "Vox Quieta", related verses with a count badge (hidden at zero), a globe that opens a
  compact language sheet (same selection logic as Settings; picking a different language in either starts a new chat,
  picking the one in use does nothing, BITB-445), and new chat. Settings is the gear in the history
  sheet's toolbar. Android's book icon is the Bible-version picker, and the iPhone header has it too: a sheet with the same choices as Settings. The related-verses button appears only once there are related verses, like Android.
- **Answer trailer hidden at display time** (BITB-446): `MessageText.displayText` strips `<!-- VERSES: ... -->` /
  `<!-- FOLLOWUPS: ... -->` (also half-received) from what a bubble shows, copies and VoiceOver reads; the stored
  message text stays raw. Plain substring search, no regex.
- **Quote colouring** (`VoxQuietaCore/QuoteScanner.swift`): text inside quotation marks becomes serif italic on an
  amber tint, using the same mark pairs and the same three-character minimum as Android's quote highlighter. It is a
  plain character scanner, never a regular expression, so `scripts/check_ios_no_verse_regex.sh` stays green. Server
  citation spans remain the only source of verse links.
- **Known contrast exception**: amber verse links on a white bubble are about 3.2:1, the same as Android; kept for parity on purpose.
- **Dark-mode quotes**: Android paints quotes with a fixed light amber in both modes; iPhone dark mode deliberately
  uses the dark palette's amber container pair instead, so quotes stay readable on the dark bubble.
- **Splash**: `UILaunchScreen` in `project.yml` uses the `LaunchBackground` colour (Android's splash brown) and the
  `LaunchLogo` image (the Android open-Bible art), both in `Assets.xcassets`.

## Follow-up chips and language-switch banner (BITB-438, slice P4b-1)

- **Follow-up chips**: the server's `follow_ups` (already stored on each assistant message) show as tappable chips
  under the latest finished answer, never while streaming, at the session limit, or when empty
  (`FollowUpChips.shouldShow`, the same rule as Android `shouldShowFollowUps`; `ChatViewModel.followUps` is derived
  from the last message, so a new send or a new chat clears them (the limit hides them), and a loaded conversation shows
  the ones stored with its latest answer). A tap goes through `ChatViewModel.sendFollowUp`, which has the same guards
  as the starter chips. `FollowUpChips.followUpsEnabled` (true) switches them off in one place. The chips wrap with
  `FlowLayout`, a small SwiftUI `Layout` (mirrored by hand for right to left, still to be checked in Arabic on a device); the row packing is `FlowPacking`, unit tested.
- **Language-switch banner**: the metadata event's `language_suggestion` shows a banner above the input bar when it
  is a supported language other than the app's (`LanguageSuggestion.visibleCode`; unknown or blank codes show
  nothing). It names the language in its own script. Switch applies it like the header language sheet
  (`AppPreferences.applyLanguageSelection`) and starts a new chat; Dismiss hides it. A new send, new chat or loaded
  conversation clears it.
- Strings are Android's (`chat_follow_ups_label`, `language_switch_banner_*`), mapped in
  `scripts/test_generate_ios_strings.py`; nothing authored for iOS.
- Tests: `App/VoxQuietaTests/ChatExtrasTests.swift`.

## First-launch overlays (BITB-444, slice P4b-2)

The About intro, the What's New sheet and the spotlight tour follow Android (`MainActivity.kt`
`resolveLaunchModals`, `AboutIntroBottomSheet`, `WhatsNewBottomSheet`, `FeatureSpotlight`) and reuse
its `about_intro_*`, `whats_new_*` and `tour_*` strings.

- **Show-once rule** (`Domain/LaunchModals.swift`, pure and unit-tested). The intro comes first and
  never on the same launch as What's New; What's New shows once per new notes version; a release
  without notes shows nothing. Flags live in `AppPreferences` (`about_intro_seen`, `tour_seen`,
  `last_seen_whats_new_version`). `FirstLaunchCoordinator` (owned by `AppEnvironment`, so a language
  switch does not show a sheet again) applies it once per cold start. The intro is marked seen when it
  closes (Continue, Read more or a swipe), not at launch.
  **Difference from Android:** Android compares version codes and records the version on the second
  launch. The iPhone app's version does not follow the release notes, so it compares the *notes* version and records it
  on the same launch that shows the intro. A new user never gets What's New right after the intro,
  and the notes of the install release are not shown.
- **About intro** (`AboutIntroSheet`): title, body, Continue, Read more (the website About page,
  `LegalLinks` with `FRONTEND_URL`). A large-detent sheet, shown once per install.
- **What's New** (`WhatsNewSheet`): `scripts/generate_ios_whats_new.py` writes
  `App/VoxQuieta/Resources/whats_new.json` (same shape as Android's) from the version in
  `.release-please-manifest.json` and `release-notes/<version>/<language>.md`; `[]` when the release has
  no folder or no English notes, and then no sheet. The build workflows (`ios-ci.yml` app job,
  `ios-testflight.yml`) and `make ios-app-test` run it before `xcodegen generate`, so a build always
  bundles the newest notes; the committed file is a snapshot of the current release. The sheet shows
  the UI language's notes (English fallback), Got it, and See all (the web changelog, since the app has
  no in-app changelog screen). `ios-ci.yml` also runs `scripts/test_generate_ios_whats_new.py`,
  which fails when the newest `release-notes/<version>/` lacks one of the 11 languages.
- **Spotlight tour** (`Domain/Tour.swift`, `SpotlightTourOverlay`): four steps (history, Bible
  version, language, input), "Step n of 4", Next / Skip / Done. It starts on first launch with an empty
  chat once no sheet is up, after the history and input frames are known (or a 2 s wait, then a step
  with an unknown frame shows its card centred without a cutout). Targets report their global frame
  through `TourTargets` (`tourTarget(_:in:)`). The overlay is modal (`.isModal`, VoiceOver lands on
  the card title), taps on the dimmed layer do nothing, the card scrolls at accessibility text sizes,
  motion respects Reduce Motion, and the geometry is laid out left to right with the card content in
  the real direction so Arabic mirrors correctly. **Settings > About > "Show app tour again"** replays
  it (Android has the same entry), also on a non-empty chat.
- **Not verified by a compiler or on a device** when written (no Swift toolchain): the macOS CI job is
  the compile gate, and the toolbar buttons' global frames (the cutout position) need a look on a phone.

## AI permission before the first message (BITB-531)

App Review Guideline 5.1.2(i) asks for a clear disclosure and explicit permission before personal
data goes to third-party AI. The app asks at the first send, not at launch, so people can look
around first.

- **One check in the send path** (`ChatViewModel.send`, again in `perform`) covers typed messages,
  starter questions and follow-up chips. Without permission nothing goes to `chat/stream` or
  `chat/finalize`; history, the chapter reader, the church finder and Settings keep working.
- **The sheet** (`AIConsentSheet`) names what is sent, who receives it (OpenRouter, Microsoft Azure,
  OpenAI) and why, and links the privacy policy. **Allow and send** stores the permission and sends
  the waiting message once; **Not now** or a swipe down sends nothing and keeps the text.
- **Settings > AI processing** grants or withdraws it. Withdrawing also stops a pending
  `chat/finalize` call.
- **Adding a recipient:** name it in `aiConsent.*` and `settings.ai.footer` (`Strings.swift` and
  `ios/Localization/ios_translations.json`) and in `frontend/public/legal/privacy-policy.md`, then
  raise `AppPreferences.aiDisclosureVersion`. Everyone is asked again at their next send.

## Church finder, contact form and diagnostic report (BITB-439, slice P4c)

Ported from Android (`ChurchFinderBanner`, `ChurchFinderBottomSheet`, `ContactFormBottomSheet`,
`DiagnosticReportBottomSheet`, `LogCollector`); the wire shapes are checked against
`docs/parity/openapi.json` by `scripts/test_ios_parity_contract.py`.

- **Church finder.** The person types a city or place; there is **no device location, no Core
  Location and no permission prompt** (Android and the web work the same way), so the app has no new
  Info.plist usage string. `POST /api/v1/church/search` (`ChurchSearchRequest`, location cut at the
  server's 200 characters) goes through the same Turnstile coordinator as chat. The sheet
  (`ChurchFinderSheet`, `ChurchFinderViewModel`) has Android's states: idle prompt, loading, error with
  Retry, "No churches found" and the result list (name, city/state/country, address, Website and Email
  buttons; only http(s) websites and valid addresses open, `ChurchLinks`). The prompt rule
  (`ChurchPrompt`, pure and tested) offers it once per chat (BITB-553): the banner above the input
  appears after the third finished exchange and goes at the next one, Find a Church turns it into the
  card in the message list, and once offered or closed it does not come back, also after "Continue".
  A new chat offers it again; a saved chat opened from history offers nothing. It is in memory only
  (not stored across launches). Android keeps the older, repeating rule until BITB-555.
  The entry in Settings (Support >
  "Search a community") is the iPhone counterpart of Android's drawer item.
  *Difference:* no "Found N churches" count line (Android uses a plural string; the iOS string
  generator has no plural support yet).
- **Contact form.** Settings > Contact > "Get in Touch" (`ContactFormSheet`, `ContactViewModel`).
  Android's subjects, order, required email (`EmailValidator`, a regex-free port of Android's check),
  the two-field bug report joined into one message, the 90-day privacy note and the 422-means-bad-email
  error. `POST /api/v1/feedback/contact` sends `email`, `subject` and `message` only (the contract's
  `user_agent` is ignored by the server and never sent). Nothing typed is logged.
- **Diagnostic report / bug report.** Settings > Support > "Send Diagnostic Report"
  (`DiagnosticReportSheet`, `DiagnosticReportViewModel`) is Android's sheet: what were you doing, what
  did you expect, a required email, then **Send report with log**, which posts subject `bug` to
  `POST /api/v1/feedback/contact`. The message is the two answers, then app version, build, iOS version,
  hardware identifier such as `iPhone15,2`, UI language and the recent log; when it would pass the
  5000-character limit the **oldest log lines are dropped** (with an "older log lines omitted" note) and
  each answer is capped at 2000 characters and the email at 254, so two full answers and the header
  still fit and only the log shrinks (`DiagnosticReport.message`). The sheet also shows that same preview, with
  **"Or save the log to this device"** (the iOS share sheet through a `UIActivityViewController`
  wrapper) and **Copy**; nothing is sent until Send is pressed.
  `DiagnosticLog` is a 200-line in-memory ring buffer (gone when the app quits, like Android's
  `LogCollector`). `APIClient` appends one line per failed request (`church.search http 500`,
  `chat.stream failed: URLError -1009`), the church and contact view models append the outcome. Each chat
  reply also leaves its sizes and times (`stream ended: 812 chars, 5300 ms, completion yes, followups 3`,
  `ChatStreamTrace`), and `DiagnosticAppEvents` logs background/foreground, memory warnings and the
  keyboard (BITB-557). Scroll positions are not logged. Callers
  pass fixed event names and error codes, never message text, tokens, addresses or anything typed;
  `DiagnosticRedactor` is a best-effort safety net, not a guarantee (control characters flattened,
  emails, URLs, bare hostnames with or without a port, dotted-quad addresses and anything with a slash
  masked, `key=value`, sensitive `key:value` and the word after `Bearer` or a lone `=` redacted, 24+
  character words redacted, 160 characters per line). To log something new, call
  `DiagnosticLog.shared.record(.info, .category, "fixed text")`.
- **Privacy.** The contact form and the bug report send an email address and free text that the
  server keeps for 90 days; a church search sends a typed place. `PrivacyInfo.xcprivacy` declares, conservatively
  (over- rather than under-declared), Email Address, Customer Support, Other Diagnostic Data (the
  bug report uploads the device model, iOS version and app log), Other User Content (rated and blocked
  chat text, kept up to 30 days; also purpose Analytics) and Coarse Location (the typed church place:
  the server neither stores nor logs it, but passes it to disciplestoday.org, whose retention we do not
  control, BITB-532): all linked, none used for tracking, purpose App Functionality; pinned by
  `scripts/test_ios_privacy_manifest.py`. **The App Privacy answers in App Store Connect must match
  this file**; they are listed in `docs/ios/app-store-compliance.md`.
- **Not verified by a compiler** when written (no Swift toolchain): the macOS CI job is the compile gate.

The log also holds the chat list's scroll position (BITB-558): when a reply starts, shows text (then every 2 seconds)
and ends, on a new chat and at the start of a drag. Numbers only; "rows" are the messages the list holds.

## Chat list scrolling (BITB-558)

- The list is a plain `VStack` over the newest messages only (`MessageWindow`, 10 of them), so no row height is
  estimated. Scrolling near the top adds 10 older ones with no button and keeps the screen still
  (`ChatListController`, which watches the `UIScrollView`). Messages appended later do not push older ones out;
  a new chat or another conversation resets the window.
- The app moves the list only after a send or when a chat is opened, and while a reply arrives only until the
  reply's top reaches the top of the screen (`ReplyFollowRule`). A drag stops it until the next send or chat
  switch. A crisis card that arrives is still shown once; nothing moves at the message limit.
- A streaming reply's text is shown at most every 0.1 s (`StreamPublisher`), with a trailing update; the first
  and the final text are never held back. A publish renders only the streaming row: finished rows are
  compared by what they show (`MessageRow`).
- A new list width (rotation, sidebar toggle) keeps the row at the top of the screen and the place in it,
  unless the list was at the end.

## Build and test

```bash
cd ios/VoxQuietaCore
swift build
swift test

# From the repository root: guard (+ its self-test) and the Swift tests
make ios-test

# App target: guard, xcodegen generate, then xcodebuild test on a simulator (macOS only).
# scripts/ios_pick_simulator.sh [iphone|ipad] chooses the simulator: the newest available device of
# that family on an iOS runtime between 17.0 and the selected Xcode's SDK. Set IOS_SIMULATOR_UDID
# (iphone) or IOS_IPAD_SIMULATOR_UDID (ipad) to force one.
make ios-app-test                    # iPhone simulator
make ios-app-test IOS_FAMILY=ipad    # iPad simulator

# Guard only (works without Swift)
bash scripts/check_ios_no_verse_regex.sh
bash scripts/check_ios_no_verse_regex.sh --self-test
```

CI (`.github/workflows/ios-ci.yml`) runs the guard and the `generate_ios_strings.py --check`
catalog job on Linux, `swift build` plus `swift test` for the
core package on a macOS runner, and the `App build and test (macOS)` job (XcodeGen, then
one `xcodebuild build-for-testing` for an iPhone and an iPad simulator, then `test-without-building`
once per device family, with empty config placeholders) for every change under `ios/`.

## iPad (BITB-428)

The app is universal (`TARGETED_DEVICE_FAMILY` `1,2`). The layout follows the **window**, never the
device: the rule is `AdaptiveLayout.mode(width:sizeClass:isAccessibilityTextSize:)` (a pure function,
unit-tested) and nothing reads the device idiom, so Split View, Slide Over and Stage Manager
re-flow for free.

| Mode | When (regular width class) | Shows |
| ---- | -------------------------- | ----- |
| compact | compact size class (iPhone, Slide Over), or narrower than 600 pt (700 pt at an accessibility text size) | Today's iPhone layout: chat, history as a sheet, verses as a sheet |
| medium | 600 pt up to 1060 pt (1280 pt at an accessibility text size) | Sidebar and chat; a verse opens as a sheet |
| wide | 1060 pt and wider (1280 pt at an accessibility text size) | Sidebar, chat and the verse reader pane |

1060 pt sits between the widest portrait window (1024 to 1032 pt, 12.9 and 13 inch) and the
narrowest current landscape window (1080 pt, the 10.2 inch iPad). Only the 9.7 inch iPad in landscape
(1024 pt) therefore gets the medium layout: three panes would leave the chat too narrow.
The sidebar can be hidden with the toggle in the chat header.

- **State survives a resize.** `ChatShellModel` owns the open chat, typed text, sheets, tour and the
  reader; it is created once per language, so rotating or resizing a window never loses them. The
  message list restores its scroll position from the id of the message at the top.
- **Verses.** A verse link, a Verses panel row or a chapter action fills the reader pane in the wide
  layout and opens the sheet otherwise. Widening with a sheet open moves its chapter into the pane;
  narrowing hides the pane but keeps its chapter. The pane has previous and next chapter and the
  translation picker. A chapter past the last one fails into the retry state until real chapter counts
  exist (BITB-435).
- **Right to left.** The panes are laid out leading to trailing, so in Arabic the sidebar and the reader
  swap sides; VoiceOver reads sidebar, chat, reader.
- **Keyboard.** Return sends, Shift+Return inserts a line break, Cmd+N starts a new chat (hardware
  keyboard). If a vertical text field turns out to swallow Return on a real device, the fallback is
  stripping a trailing line break when a hardware keyboard is attached.
- **Tour.** A step whose target is not on screen is left out.
- **Strings.** Pane labels and the reader's empty state are in `Localization/ios_translations.json`
  (machine-drafted, review under BITB-430).

Owner steps on a real iPad (not provable in CI): portrait, landscape, Split View and Slide Over
resizing with a chat open; a hardware keyboard (Return, Shift+Return, Cmd+N); Arabic; the largest
Dynamic Type size; VoiceOver pane order.

## App Store screenshots (BITB-536)

No Mac needed: on GitHub open Actions, "iOS Store Screenshots", Run workflow, then download the
`app-store-screenshots` artifact (kept 30 days). It holds `iphone/` (portrait) and `ipad/` (landscape, 13")
PNGs in sizes App Store Connect accepts.

- `Screenshots/StoreScreenshots.swift` walks the real app on both simulators and takes the pictures.
- `scripts/ios_screenshots.py` is the mock server with the sample conversations (`CONVERSATIONS`; the verse
  text comes from `data/bible/kjv.json`), picks the simulators and checks the sizes. Its tests:
  `python -m pytest scripts/test_ios_screenshots.py`.
- `screenshots.yml` is a separate XcodeGen spec on top of `project.yml`, so nothing of this is in the app.

To change a question, edit it in both the script and the Swift file; a test compares them. The workflow also
runs on pull requests that change these files.

## TestFlight upload (slice 4)

`.github/workflows/ios-testflight.yml` archives the app with cloud-managed signing (App Store
Connect API key, no certificate repository) and uploads it to TestFlight with plain `xcodebuild`.
It runs on manual dispatch and, since BITB-436, automatically on every push to `main` that changes the app itself (see *Automatic uploads* below), on `macos-15-intel`, and never prints a secret or variable value.
The helper `scripts/ios_testflight.py` (tested by `scripts/test_ios_testflight.py`) validates the
inputs, checks that the archived Info.plist declares iPhone and iPad with four iPad orientations
(`check-device-family`; App Store Connect refuses an iPad-capable build without them), writes the git-ignored `ios/Config/Local.xcconfig`, the API key file (mode 0600, removed in
an `always()` step) and the ExportOptions plist, and computes the build number.

| Kind | Name | Content |
| ---- | ---- | ------- |
| Environment secret | `APPSTORE_ISSUER_ID` | App Store Connect API issuer id (UUID) |
| Environment secret | `APPSTORE_KEY_ID` | API key id (10 characters) |
| Environment secret | `APPSTORE_KEY_P8` | base64 of the downloaded `AuthKey_<id>.p8` file |
| Environment secret | `APPLE_TEAM_ID` | Apple Developer team id (10 characters) |
| Variable | `IOS_API_BASE_URL` | API base address (https only) |
| Variable | `IOS_TURNSTILE_SITE_KEY` | Cloudflare Turnstile site key |
| Variable | `IOS_FRONTEND_URL` | public web app address (https only) |

Encode the key with `base64 < AuthKey_<id>.p8 | tr -d '\n'` and paste the output into the secret.

**Build number scheme.** The Unix time (seconds) when the macOS job starts (`ios_testflight.py build-number`, BITB-088). It rises with every upload and every re-run, so a release tag that waits for iOS CI in the gate still lands above a push to `main` that started later. The old scheme, `run number * 10 + attempt` (about 350 at the time), is far below it. Two macOS jobs that start within 10 to 20 minutes of each other can still upload out of order; re-run the one that failed.

**Automatic uploads (BITB-436).** A push to `main` that touches `ios/App/`, `ios/VoxQuietaCore/`, `ios/project.yml`, `ios/Config/` or `ios/Localization/` (test folders excluded) starts the workflow by itself and always uploads (never a dry run). Docs-only, test-only and workflow-only merges do not start it, and neither do the What's New PR and the Release PR: the tag builds the release (BITB-564). Put `[skip testflight]` in the squash-merge commit message to skip one upload. Runs share the concurrency group `ios-testflight`: one runs at a time and only the newest pending run is kept (a pending manual dry run can be replaced by an automatic one). Put the skip token in the PR title or the squash commit message so it reaches the merge commit. Each upload goes through Apple's processing (about 5 to 30 minutes) and testers may be notified per build. If a build shows "Missing Compliance", answer the encryption question once (standard HTTPS only). The secrets and variables above must stay configured, or the run fails at `check-env`.

**How to dispatch.** The workflow only appears in the Actions tab once it is merged to the default
branch. Then: Actions, "iOS TestFlight", "Run workflow". The optional `xcode_version` input (digits and dots, e.g. `16.4`) selects that Xcode; empty selects the highest `Xcode_<version>.app` on the runner (`pick-xcode`), and the job fails clearly if the requested one is missing. Run it **first with `dry_run` ticked**
(archive and export with signing, no upload), then again with it cleared to upload. The
marketing version follows the release manifest (*App version*, below); `1.0.0` in `project.yml` is only the local default (BITB-531).

**Release tags (BITB-088).** A `vX.Y.Z` tag from release-please also runs this workflow. A `gate` job (Ubuntu) goes first, and it needs the setup below, once: a tag run uses the workflow file of the tagged commit, so restrict who can create, move or delete `v[0-9]*.[0-9]*.[0-9]*` tags (a tag ruleset with restrict creations, updates and deletions) and allow that pattern in the `testflight` environment. The gate: the tag must equal the version in `.release-please-manifest.json` (`ios_testflight.py check-tag`), and iOS CI must be green on the tagged commit (`ci-verdict`, polled for up to 45 minutes; no iOS CI run after 10 minutes fails). The macOS job runs only when the gate passed or was skipped (a push to `main` or a dispatch). It uploads to TestFlight and never submits for App Review. `docs/RELEASE_PROCESS.md`, "iOS publish chain", has the whole flow and what to do when one store fails.

**App version (BITB-088, BITB-564).** A release tag is built with `MARKETING_VERSION=<version in .release-please-manifest.json>`, the same number as the tag and as Android's `versionName`. A test build (push to `main`, or a dispatch from it) gets the next patch version, `1.65.1` after release `1.65.0`, because Apple takes no more builds of a version once it is approved (`ios_testflight.py marketing-version`, by `GITHUB_REF_TYPE`; a manifest that is not `X.Y.Z` fails the run). The `1.0.0` in `ios/project.yml` is only the default for a local build. If App Review rejects a version, rename the unreleased version in App Store Connect to the new number and attach a newer build; it does not need to be built as the old number.

**Xcode and SDK minimum.** The runner image's default Xcode was 16.4 when this was written. Apple may require a newer SDK for new uploads; this was not confirmed, so check Apple's developer news (the "Upcoming requirements" posts). If the upload is rejected for an SDK reason and no suitable `Xcode_<version>.app` is installed on `macos-15-intel`, the runner label in `ios-testflight.yml` (and `ios-ci.yml`) has to change to a newer image.

**Who can run it.** The four secrets belong to the GitHub Environment `testflight` (*Settings > Environments*), and
the job names it (`environment: testflight`). Set the environment up with *Deployment branches and tags* = *Selected
branches and tags* with the branch rule `main` and, for release tags (BITB-088), the tag rule `v[0-9]*.[0-9]*.[0-9]*`, and no required reviewers (they would hold up the automatic
uploads). A run dispatched from any other branch is then refused before it starts, so a dry run also has to run from
`main`. The three variables stay at repository level. Do not keep repository-level copies of the four secrets: any
branch could read those.

**Workflow lint.** `scripts-tests.yml` has an `actionlint` job (`actionlint-py==1.7.12.25`) that lints only `.github/workflows/ios-testflight.yml`. Locally: `pip install actionlint-py==1.7.12.25 && actionlint .github/workflows/ios-testflight.yml`.

**Expected outputs** (the xcodebuild lines are from memory, not yet observed). `check-env` prints one `ok:` line; the archive step ends with
`** ARCHIVE SUCCEEDED **`; the export step ends with `** EXPORT SUCCEEDED **` (dry run) or
`Upload succeeded` / `** EXPORT SUCCEEDED **` after the upload (real run). The build shows up in
App Store Connect, My Apps, Vox quieta, TestFlight, "iOS builds" after Apple finishes processing
(usually 5 to 30 minutes), possibly with a "Missing Compliance" prompt cleared automatically
because `ITSAppUsesNonExemptEncryption` is false.

**Add an internal tester.** App Store Connect, Users and Access, make sure the person has an
Apple ID on the team; then TestFlight, Internal Testing, "+" to create a group, add the person and
the build. They install it from the TestFlight app on their iPhone.

**Failure modes.**

- Missing or malformed secret or variable: `check-env` names it (never the value). Fix the
  secret or variable and re-run.
- Signing fails with a permissions or "cloud signing" message: the API key role is too low.
  Recreate the key with **Admin** access (App Manager may not be enough for cloud signing
  operations), replace the three key secrets and dispatch a new run.
- "The bundle version must be higher" or a duplicate build: a build with that number already
  exists. Dispatch a new run or re-run the job (the build number is the Unix time when it starts, so it is higher).
- "Revoke certificate" or "No profiles ... Apple Development" at the Archive step: this was the
  2026-12-18 failure. Automatic signing at archive time makes Xcode create an Apple Development
  certificate on the throwaway runner and lose its key, so the next run fails. The workflow now
  builds the archive unsigned and signs only at export, with the cloud-managed distribution
  certificate. If an old stray Apple Development certificate is still listed in the developer
  portal and a signing step names it, revoke it there.
- Export reports no devices or no matching profile: register your iPhone in the developer portal,
  Certificates, Identifiers & Profiles, Devices, then dispatch a new run.
- "PrivacyInfo.xcprivacy / Assets.car is missing from the archived app bundle": the
  `Check archive contents` step failed; the XcodeGen resource handling needs a fix.
- Icon or privacy manifest errors at processing (`ITMS-90xxx` emails): the icon must be a 1024 px
  opaque PNG (`scripts/render_ios_app_icon.js`) and `PrivacyInfo.xcprivacy` must declare every
  required-reason API the app uses (today only `UserDefaults`, reason `CA92.1`).
- Logs are uploaded as the `ios-testflight-logs` artifact on failure (3 days), with the key id,
  issuer id and team id blanked.

## Owner actions required before a TestFlight build can exist

None of these can be done by an agent (the Apple account and a physical iPhone are owner-only).
Tracked on BITB-087.

- [x] Enrol in the Apple Developer Program (done 2026-12-17).
- [ ] Record the listing developer name in `docs/ios/delivery-approach.md`.
- [x] Create the App Store Connect record and reserve the bundle id (`org.voxquieta.app`
      registered, app record created 2026-12-17; the bundle id cannot change after first
      submission).
- [x] Build machine: GitHub-hosted macOS runner (decided with slice 4).
- [ ] Record the macOS runner cost after the first runs.
- [ ] Run the Turnstile WKWebView probe on a physical iPhone
      (`docs/ios/turnstile-wkwebview-probe.md`) and record the observed result. If no token can
      be obtained, stop: every POST would 403.
- [x] Signing strategy decided: cloud-managed signing with the API key (no `match`).
- [x] Create the App Store Connect API key and add the four secrets and three variables listed
      under *TestFlight upload (slice 4)* (done 2026-12-17).
- [ ] If signing fails with a permissions message, recreate the key with Admin access.
- [ ] If the archive step reports no devices, register your iPhone in the developer portal Devices
      list.
- [ ] Optional: move the secrets to a `main`-only GitHub Environment (see *Who can run it*).
- [ ] App Store Connect App Privacy questionnaire: enter the five answers in
      `docs/ios/app-store-compliance.md`; they match the privacy manifest.
- [ ] Dispatch `iOS TestFlight` with `dry_run` ticked and confirm archive and export succeed.
- [ ] Dispatch it again without `dry_run` and confirm the build appears in TestFlight.
- [ ] Add yourself as an internal tester and install the build.
