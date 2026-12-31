---
id: BITB-439
status: done
priority: P2
kind: feature
milestone: R2
size: L
created: 2026-12-18
prs: [1457, 1553, 1557]
follow_ups: [BITB-451, BITB-452]
depends_on: [BITB-437]
---

# BITB-439: iPhone Church Finder, Contact Form, Diagnostic Report (BITB-429 P4c)

Slice P4c of BITB-429. Church finder, contact form and diagnostic report as on Android.

## User story

As an iPhone user, I can find a church near a place I type, write to the Vox Quieta team from
Settings, and look at and share a diagnostic report when something goes wrong, in my own language.

## Owner decisions (2026-12-19)

- **Church finder location:** typed city or place only, exactly like Android and the web. No Core
  Location, no permission prompt, no new Info.plist usage string.
- **Diagnostic report:** same as Android: a bug-report form (what were you doing, what did you
  expect, required email) that sends the answers, device and app facts and the app log through the
  contact endpoint ("Send report with log"), plus "save the log to this device" through the iOS share
  sheet (and Copy). Nothing is sent until the person presses Send.

## Functional requirements

- Church banner above the input after the third finished exchange, inline card in the message list
  from the fifth, close button, Find a Church; per session in memory like Android (a new chat clears
  it). Entry in Settings (Support > Search a community) for the Android drawer item.
- Church sheet: text field (English city name hint), required validation, Search, loading, results
  (name, city/state/country, address, Website and Email buttons), "No churches found" with hint, error
  with Retry. `POST /api/v1/church/search` through the Turnstile coordinator.
- Contact form (Settings > Contact > Get in Touch): five subjects, message or the two bug-report
  answers, required valid email, privacy note, Send with spinner, success screen, error text (422 reads
  as a bad email). `POST /api/v1/feedback/contact` with `email`, `subject`, `message` only.
- Diagnostic report (Settings > Support > Send Diagnostic Report): both answers and a valid email
  required; Send posts subject `bug` to the contact endpoint with the answers first, then device and
  app facts and the recent log, cut to the 5000-character limit by dropping the OLDEST log lines (each answer is capped at 2000
  characters and the email at 254, so the answers always fit and only the log shrinks). A preview shows what a report contains; the share sheet and Copy are the
  secondary actions. `DiagnosticLog` is a bounded in-memory ring buffer with redaction; failed requests
  and church or contact outcomes append content-free lines.

## Non-functional requirements

- All 11 languages (Android wording for 52 strings; 5 iOS-only strings (the diagnostic preview
  headings and Copy) authored and machine-drafted, native review under BITB-430). Arabic mirrors (leading/trailing layout only).
- VoiceOver labels on every control, 44 pt targets, Dynamic Type safe (wrapping text, scrolling sheets),
  modal sheets, colours from `Theme.swift`.
- No regular expressions in Swift (`scripts/check_ios_no_verse_regex.sh` stays green); no addresses,
  keys or user text in the log; no new permissions.

## Acceptance criteria

- [x] Banner trigger rule, dismissal and reset are a pure type with tests (`ChurchPrompt`, `ChurchFinderTests`).
- [x] Church request and response, form validation, request bodies, view models with fake clients and the
  client with a scripted transport are unit-tested; wire keys, enum values and limits are checked against
  `docs/parity/openapi.json` (`scripts/test_ios_parity_contract.py`).
- [x] Log ring buffer, redaction, report text and "typed text never reaches the log" are tested
  (`DiagnosticReportTests`, `ChurchFinderTests`, `ContactFormTests`).
- [x] Every new string exists in all 11 languages (`SupportStringsTests`, `scripts/test_generate_ios_strings.py`).
- [x] Parity registry rows `church-finder`, `contact-form` and `diagnostic-report` are `synced` for iOS.
- [x] macOS CI green (the Swift was written without a compiler; CI is the first compile).
- [x] Owner step: try church search, the contact form and the diagnostic share on a TestFlight build (owner confirmed 2026-12-29)
  (Arabic layout, large text, VoiceOver, offline error).
- [x] `PrivacyInfo.xcprivacy` declares, conservatively, Email Address, Customer Support and Other
  Diagnostic Data (the bug report uploads device model, iOS version and the app log) as collected and
  linked, no tracking, purpose App Functionality (pinned by `scripts/test_ios_privacy_manifest.py`).
- [x] Owner step: enter these categories in the App Store Connect App Privacy answers (BITB-088). A typed
  church place counts as Coarse Location (decided in BITB-532, which lists all answers). The contact form and the bug report
  send an email address and free text kept for 90 days; a church search sends a typed place. (owner confirmed 2026-12-29)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).

## Decisions and differences from Android

- Banner and card state is per session in memory, exactly as on Android; "dismissal persisted like
  Android" therefore means it is not stored across launches.
- No "Found N churches" count line: Android uses a plural string and the iOS string generator has no
  plural support (BITB-451).
- Diagnostic report follows Android: send through the contact endpoint, plus save-to-device via the
  share sheet. iPhone adds a preview of the report and Copy.
- Settings > Support > "Search a community" calls the same `ChatViewModel.openChurchFinder()` as the
  banner (Android drawer item), so the inline card behaves the same.
- Wording differences accepted: church 4xx errors and request timeouts read slightly differently from
  Android (iOS reuses its chat error texts: offline, server, verification, generic).
- Contact requests leave out `user_agent` (the server ignores it, BITB-329).

## Out of scope

- Device-location "Use my location" for the church finder (cancelled, BITB-450: the owner keeps the location typed).
- A church-count plural line (BITB-451).
- Form validation feedback changes (BITB-452).

## Follow-ups

- BITB-451: plural strings in the iOS generator and `LocalizedBundle`, then the "Found N churches" line.
- BITB-452: explain a disabled Send button (touched on focus loss) on the contact and diagnostic forms,
  Android and iPhone.
