---
id: BITB-439
status: in-progress
priority: P2
kind: feature
milestone: R2
size: L
created: 2026-12-18
prs: []
follow_ups: []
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
- **Diagnostic report:** app-level log plus device and app facts, shown in a sheet and shared through
  the iOS share sheet; nothing leaves the phone unless the user shares it.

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
- Diagnostic report (Settings > Support): device and app facts, recent log lines, Share and Copy.
  `DiagnosticLog` is a bounded in-memory ring buffer with redaction; failed requests and church or
  contact outcomes append content-free lines.

## Non-functional requirements

- All 11 languages (Android wording for 41 strings; 8 iOS-only diagnostic strings authored and
  machine-drafted, native review under BITB-430). Arabic mirrors (leading/trailing layout only).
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
- [ ] macOS CI green (the Swift was written without a compiler; CI is the first compile).
- [ ] Owner step: try church search, the contact form and the diagnostic share on a TestFlight build
  (Arabic layout, large text, VoiceOver, offline error).
- [ ] Owner step: App Store Connect App Privacy answers (BITB-088): the contact form sends an email
  address and free text kept for 90 days (Contact Info > Email Address, User Content > Customer
  Support); a church search sends a typed place. `PrivacyInfo.xcprivacy` still declares no collected
  data types, as for chat.

## Decisions and differences from Android

- Banner and card state is per session in memory, exactly as on Android; "dismissal persisted like
  Android" therefore means it is not stored across launches.
- No "Found N churches" count line: Android uses a plural string and the iOS string generator has no
  plural support.
- Diagnostic report is share-only. Android's sheet also sends the report through the contact endpoint
  ("Send report with log"); iPhone does not upload anything.
- Contact requests leave out `user_agent` (the server ignores it, BITB-329).

## Out of scope

- Device-location "Use my location" for the church finder (needs a permission and a privacy answer).
- Uploading the diagnostic report (Android's send-with-log path).
- A church-count plural line.
