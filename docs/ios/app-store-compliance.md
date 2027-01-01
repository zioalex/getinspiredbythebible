# App Store Compliance Checklist (iOS)

Modelled on `docs/android/play-console-compliance.md`: Console-only items have no home in the codebase and are easy to lose — track them here, check off and archive, don't delete.

Pre-recorded BITB-085 decisions: **no Ko-fi/donate entry point on iOS v1** (Guideline 3.2.1(vi)); no accounts, no IAP, no ads, no tracking, no permissions beyond network (Android requests only `INTERNET` + `ACCESS_NETWORK_STATE`); `ITSAppUsesNonExemptEncryption = false` (HTTPS only); privacy answers derived from the settled Play Data safety position (chat text shared with OpenRouter/Azure OpenAI to generate + safety-screen; no location).

## Open items

- [x] Guideline 5.1.2(i): the app discloses which AI services receive chat text and asks permission before sending it (BITB-531). Cite this in the review notes.
- [x] App Store Connect record + bundle `org.voxquieta.app` (BITB-085). (owner, 2026-12-30)
- [x] `PrivacyInfo.xcprivacy` + App Privacy label answers (BITB-088). The file is complete (BITB-532); enter the answers below in App Store Connect. (owner, 2026-12-30)
- [x] Age rating: answer the questionnaire in App Store Connect using the reasoning in *Age rating* below, then tick this and record the rating you got (BITB-088). (owner, 2026-12-30)
- [x] Review notes: paste `ios/fastlane/metadata/review_information/notes.txt` into App Store Connect > App Review Information > Notes (covers Guideline 4.2, 5.1.2(i), the safety pipeline, no account/IAP/ads/tracking). Pinned by `scripts/test_ios_store_metadata.py`. (owner, 2026-12-30)
- [x] Metadata under `ios/fastlane/metadata/en-US/` (English-only v1, limits pinned by `scripts/test_ios_store_metadata.py`). Enter each file's text in App Store Connect (nothing uploads it). The per-release *What's New in This Version* text is `release-notes/<version>/app-store.txt` (BITB-574).
- [x] Screenshots: run the *iOS Store Screenshots* workflow (BITB-536) and upload its `app-store-screenshots` artifact for the required iPhone and iPad sizes. (owner, 2026-12-30)
- [x] Support and privacy URLs entered: `https://voxquieta.org/en/about` and `https://voxquieta.org/en/privacy` (see the `*_url.txt` files). (owner, 2026-12-30)
- [x] Owner step: China mainland deselected under Pricing and Availability (owner decision 2026-12-28, BITB-088 Part B). (owner, 2026-12-30)
- [x] Owner step: pick a price (Free) and the availability list; no in-app purchases, no donation link (Guideline 3.2.1(vi)). (owner, 2026-12-30)

- [x] First submission for App Review sent by hand in App Store Connect (owner, 2026-12-30). Record the age rating Apple assigned and the review outcome under *Age rating* and *Review history* below.
- [x] Review outcome: approved, or rejected with the guideline cited (BITB-088). Approved and live on the App Store (owner, 2027-01-01).

## Review history

Add one dated line per review: the outcome, the guideline cited if rejected, and what changed.

- 2027-01-01 (owner report): the first version submitted by hand was **approved** and is live at
  <https://apps.apple.com/app/vox-quieta/id6848645007>. No rejection happened (owner, 2027-01-01). The
  owner gave no version number; add it here.

## App Privacy answers (BITB-532)

Must match `ios/App/VoxQuieta/PrivacyInfo.xcprivacy` (pinned by `scripts/test_ios_privacy_manifest.py`). Data collected: yes. Used for tracking: no, for every type. Linked to the user: yes, for every type (the cautious choice).

| Data type | What it is | Purpose |
|---|---|---|
| Email Address | Contact form and bug report, 90 days | App Functionality |
| Customer Support | Contact messages, 90 days | App Functionality |
| Other Diagnostic Data | Device model, iOS version and log in bug reports, 90 days | App Functionality |
| Other User Content | Chat text: rated chats and messages blocked by the safety system (up to 30 days with us); AI services may also keep what they receive (OpenAI up to 30 days) | App Functionality, Analytics |
| Coarse Location | Place typed in the church finder: not stored or logged by us, passed to disciplestoday.org | App Functionality |

## Age rating (BITB-088)

Answer honestly, not optimistically. The reasoning, so the answers can be re-checked when Apple changes the form:

- **Violence, death, grief.** The Bible is the subject, so answers can discuss war, killing and death in a biblical
  context ("David killed Goliath"). That is the same tension BITB-020 solved for the content filter: it is
  discussion of scripture, not depicted violence. Answer the violence questions for *infrequent, mild text
  references*, not for realistic depictions.
- **AI-generated content.** Every answer is model-generated. Say so where the form asks about AI chat or
  generated content. Messages are screened before an answer is written (Llama Guard 3 through OpenRouter, OpenAI
  Moderation as fallback; `CONTENT_SAFETY_ENABLED` is on in production, `CONTENT_SAFETY_MODE=ml_only`,
  `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md`). A crisis message gets a resources card, not an ordinary answer.
- **User-generated content and contact between users.** None. There is no user-to-user messaging and nothing a
  user writes is shown to another user.
- **Mature/sexual content, gambling, drugs, horror, profanity.** None.
- **Medical and mental-health topics.** The app comforts and points to scripture and to crisis resources; it gives
  no medical advice. If the form asks, answer for *infrequent* wellness/mental-health themes, never for advice.
- **Web access and purchases.** No in-app purchases. Links open verses, the privacy policy and church websites.

Rating Apple assigned (owner screenshot of *App Information > Age Ratings*, 2026-12-30): **13+** in 172 countries or
regions, **16+** in Vietnam, **A12** in Brazil, **12+** in the Republic of Korea; operating systems earlier than
version 26 show a global 12+ with regional exceptions. Age Suitability URL: empty. Record any change you made after a
rejection.

Other *App Information* values seen the same day: primary category Health & Fitness, no secondary category;
subtitle "Get inspired by the Bible". The repo listing text under `ios/fastlane/metadata/en-US/` was aligned with
the App Store Connect text on 2026-12-30 (keywords include the owner's choice of `depression`, `anxiety` and
`burnout`; the description carries the storage claim, 90 days for support and bug reports and rated answers,
up to 30 days for messages the safety check blocks).

## Review notes

The text to paste lives in `ios/fastlane/metadata/review_information/notes.txt`, not in the web form alone, so it
can be reviewed in a PR. Update it with the app: the consent sheet wording (BITB-531), the 10-message limit
(BITB-023, BITB-471) and the list of AI services must stay true. If App Review rejects the app, add a dated
line here with the guideline cited and what changed.

## General checklist for future Apple policy announcements

1. Read the announcement in full; note effective date and deadline.
2. Triage against this app (no accounts, no location, user↔AI chat only, no UGC surface).
3. Split code vs Connect-only work; do Connect items in App Store Connect, then check boxes here with PR/commit links.
