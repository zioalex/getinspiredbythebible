# App Store Compliance Checklist (iOS)

Stub for BITB-088 to fill. Modelled on `docs/android/play-console-compliance.md`: Console-only items have no home in the codebase and are easy to lose — track them here, check off and archive, don't delete.

Pre-recorded BITB-085 decisions: **no Ko-fi/donate entry point on iOS v1** (Guideline 3.2.1(vi)); no accounts, no IAP, no ads, no tracking, no permissions beyond network (Android requests only `INTERNET` + `ACCESS_NETWORK_STATE`); `ITSAppUsesNonExemptEncryption = false` (HTTPS only); privacy answers derived from the settled Play Data safety position (chat text shared with OpenRouter/Azure OpenAI to generate + safety-screen; no location).

## Open items

- [x] Guideline 5.1.2(i): the app discloses which AI services receive chat text and asks permission before sending it (BITB-531). Cite this in the review notes.
- [ ] App Store Connect record + bundle `org.voxquieta.app` (BITB-085).
- [ ] `PrivacyInfo.xcprivacy` + App Privacy label answers (BITB-088). The file is complete (BITB-532); enter the answers below in App Store Connect.
- [ ] Age rating: biblical grief/violence context + LLM-generated content disclosure; review notes cite pre-generation safety (`CONTENT_SAFETY_ENABLED` on in prod), no user-to-user content.
- [ ] If native SwiftUI passes the BITB-085 gates, Guideline 4.2 review notes cover native streaming chat, offline history, Dynamic Type, light/dark, and 11 locales.
- [ ] Screenshots, metadata under `ios/fastlane/metadata/` (English-only v1), What's New from `CHANGELOG.md`.

## App Privacy answers (BITB-532)

Must match `ios/App/VoxQuieta/PrivacyInfo.xcprivacy` (pinned by `scripts/test_ios_privacy_manifest.py`). Data collected: yes. Used for tracking: no, for every type. Linked to the user: yes, for every type (the cautious choice).

| Data type | What it is | Purpose |
|---|---|---|
| Email Address | Contact form and bug report, 90 days | App Functionality |
| Customer Support | Contact messages, 90 days | App Functionality |
| Other Diagnostic Data | Device model, iOS version and log in bug reports, 90 days | App Functionality |
| Other User Content | Chat text: rated chats and messages blocked by the safety system (up to 30 days with us); AI services may also keep what they receive (OpenAI up to 30 days) | App Functionality, Analytics |
| Coarse Location | Place typed in the church finder: not stored or logged by us, passed to disciplestoday.org | App Functionality |

## General checklist for future Apple policy announcements

1. Read the announcement in full; note effective date and deadline.
2. Triage against this app (no accounts, no location, user↔AI chat only, no UGC surface).
3. Split code vs Connect-only work; do Connect items in App Store Connect, then check boxes here with PR/commit links.
