---
lastUpdated: 2026-12-30
---

# Privacy Policy

Last updated: December 30, 2026

## Who We Are

Vox Quieta ("we", "us", "our") is a free Bible inspiration app. Our website is [https://voxquieta.org](https://voxquieta.org).

## What Data We Collect

### Data You Provide

- **Chat messages**: The text you type is sent to our API, which forwards it to third-party
  AI service providers (listed below) solely to generate a Scripture-based response and to
  screen it for safety. We do not store your messages on our servers beyond the time needed
  to generate a response, except messages blocked by our safety system, which may be kept for
  up to 30 days as described under Data Retention. Messages you choose to rate by submitting feedback are kept as described under Feedback.
- **Feedback**: Optional thumbs-up/thumbs-down ratings you submit on responses, with an optional reason and comment. When you submit feedback, we store your message, the AI's reply and your comment for 30 days, and the rating, reason, message identifier and technical details (model, response time, verse references) for 90 days, only to improve our answers. Your session identifier is stored only as a one-way hash.
- **Contact form**: If you write to us through the contact form, we store the subject, your message and the email address you give for 90 days, only to answer you. Your session identifier is stored only as a one-way hash, and your browser or device details are not stored.
- **Church finder**: If you search for a church, the city or place you type is sent to our API, which passes it to [disciplestoday.org](https://disciplestoday.org) to find churches there. We do not store it, and we do not pass on your name, email address, IP address or session identifier. The place is only what you type: we do not read your device's location.
- **Bug reports from the mobile app**: If you choose to send a bug report, we store your answers, your email address, the app version, your device model, operating system version, app language and a short technical log for 90 days, only to fix the problem and answer you.

### How Your Messages Are Processed by AI

To answer your questions, our API sends the text of your message to the following third-party
AI providers:

- **OpenRouter** — receives your message text to generate the Scripture-based response
  (large-language-model completion) and to screen messages for safety (Llama Guard
  content-safety check).
- **Azure OpenAI (Microsoft)** — receives your message text to compute text embeddings used
  to find the most relevant Scripture passages.
- **OpenAI** — receives your message text only when our primary safety check (Llama Guard)
  is temporarily unavailable, to screen it for safety (OpenAI Moderation).
- **Azure AI Content Safety (Microsoft)** — receives your message text only when our earlier safety checks are unavailable, to screen it for safety.

Your message text is used by these providers **only** to generate or safety-screen the
response to that message. It is not used by us — or, per each provider's API terms, by the
provider — to train their general-purpose AI models, and it is never used for advertising or
sold. Each provider may retain it under its own data-handling terms: OpenAI keeps the message
text it receives for up to 30 days for abuse monitoring, after which it is deleted unless the
law requires otherwise. See [OpenRouter's privacy policy](https://openrouter.ai/privacy),
[Microsoft's privacy statement](https://privacy.microsoft.com) and
[OpenAI's API data privacy commitments](https://openai.com/enterprise-privacy/) for each
provider's own data-handling practices.

**Your permission in the iPhone and iPad app**: Before your first message is sent, the app names these AI services and asks for your permission. You can withdraw it at any time in **Settings > AI processing**. After that, no message is sent to them until you allow it again.

### Data Collected Automatically

- **Crash reports**: If the app crashes, Firebase Crashlytics collects anonymised diagnostic
  information (device model, OS version, app version, stack trace). No personal identifiers
  are included.
- **Usage analytics**: Firebase Analytics collects anonymised usage events (screen views,
  feature interactions) to help us improve the app. No personal identifiers are included.

Firebase is used in the Android app only. The iPhone and iPad app and the website do not use Firebase, so the two items above do not apply to them.

### Data We Do NOT Collect

- We do not require account registration.
- We do not collect your name, email address, or phone number, except the email address you choose to give in the contact form or in a bug report.
- We do not track your location.
- **Approximate country, for emergency numbers only**: If your message suggests that you or someone else may be in danger, we infer your country from your connection (Cloudflare's country header) or your device language, solely to show the right local emergency and crisis phone numbers. It is never stored on our servers; the card itself is saved only with your conversation, on your device. If you pick a different country on the card, that country is sent to us only to look up its numbers and is not stored on our servers.
- We do not sell your data to third parties.

## Conversation History

Conversation history is stored **locally on your device only** and is never uploaded to our
servers, except a message and reply you choose to rate (see Feedback):

- **Mobile app:** an encrypted on-device database (Room/SQLite).
- **Web app:** your browser's local storage (IndexedDB), on the device you use.

You can view, rename, delete, or clear this history at any time. You may also export it as a
**passphrase-encrypted file** to move it to another of your own devices — the file is encrypted
with a passphrase only you know, so it stays in your hands even in transit.

## Third-Party Services

| Service                             | Purpose                                                                                                  | Privacy Policy                                                                  |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Firebase Crashlytics (Google)       | Crash reporting (Android app only)                                                                       | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| Firebase Analytics (Google)         | Anonymised usage analytics (Android app only)                                                            | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| OpenRouter                          | AI response generation and content-safety screening                                                      | [openrouter.ai/privacy](https://openrouter.ai/privacy)                          |
| Azure OpenAI (Microsoft)            | Text embeddings for Scripture search                                                                     | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| OpenAI                              | Backup content-safety screening (only when the primary check is unavailable)                             | [openai.com/enterprise-privacy](https://openai.com/enterprise-privacy/)         |
| Azure AI Content Safety (Microsoft) | Backup content-safety screening (only when earlier checks are unavailable)                               | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| SMTP2GO                             | Email notifications to the operator about feedback and contact messages; they contain no message content | [smtp2go.com/privacy](https://www.smtp2go.com/privacy/)                         |
| Disciples Today                     | Church finder: finds churches near the place you type                                                    | [disciplestoday.org/privacy-policy](https://disciplestoday.org/privacy-policy/) |

## Read Aloud

The Listen button reads answers aloud with your browser's built-in speech synthesis. By default it uses only offline voices installed on your device, so the text of the answer never leaves your device for this feature.

Some browsers offer only online voices for your language. We use an online voice only if you choose "Allow online voices". In that case your browser sends the text of the answer being read to the browser vendor's speech service (for example Google, Microsoft or Apple), which handles it under its own terms; we do not receive or store it. Your choice is saved only on your device, and you can revoke it at any time with the "Allow online voices" switch in the menu, which also stops any reading in progress.

We count read-aloud use anonymously, by language, browser family and operating system family (for example "Firefox on Linux"), so we can tell where the feature works and where it fails. These counts contain no text, voice names, user-agent strings, IP addresses or identifiers.

## Data Retention

- **Chat messages**: Not retained on our servers, except messages blocked by our safety system (see below). Messages you choose to rate by submitting feedback are kept as described under Feedback.
- **Messages blocked by our safety system**: When our safety system blocks a
  message, a privacy-minimal record may be kept for a short time (up to 30
  days) so we can improve the filter. The record contains the message text
  (capped in length), which safety stage blocked it, and a one-way hash of
  the session identifier. We do not store your IP address, account, or
  any user-agent string with these records, and they are not used for any
  purpose other than tuning the safety filter.
- **Anonymous retrieval-quality statistics**: To improve how we find
  relevant Bible passages, we may keep anonymous records for up to 90 days
  when a search returns weak or no results. A record contains only derived
  information: the topics detected, the language and Bible translation,
  relevance scores, verse references, and a one-way hash of the session
  identifier. It never contains the text of your message or of the reply,
  and we do not store your IP address, account, or any user-agent string
  with it. These records are used only to improve search quality.
- **Feedback**: Your message, the AI's reply and your comment are kept for 30 days and then deleted. The rest of the feedback record (rating, reason, message identifier, model, response time, verse references and a one-way hash of the session identifier) is kept for 90 days and then deleted. The notification emails we receive contain no message text.
- **Contact form messages**: The subject, message, email address you gave and a one-way hash of the session identifier are kept for 90 days and then deleted. They are used only to answer you. Bug reports from the mobile app are kept for the same time.
- **IP addresses**: We do not store your IP address with feedback, contact form messages or bug reports.
- **Crash reports & analytics**: Retained by Google for up to 14 months per their standard policy. Android app only.
- **Local conversation history**: Stored on your device until you delete it via the app or uninstall the app.

## Your Rights (GDPR)

If you are in the European Economic Area, you have the right to:

- Access the personal data we hold about you.
- Request deletion of your data.
- Object to processing of your data.

We do not ask for an account, so most requests can be fulfilled by clearing
your local conversation history within the app. Feedback and contact-form data can be found and
deleted on request: send us the message identifier or the approximate date and time you sent it (feedback) or the email address you used
(contact form or bug report) at the address below. Records of messages
blocked by our safety system are stored without your IP address, account or device details and
are deleted automatically within 30 days; because they are not linked to your identity, we usually cannot tell which
record is yours, but you can contact us about them at the address below. For crash/analytics data held by
Google, please refer to Google's privacy controls at
[myaccount.google.com](https://myaccount.google.com). For data handled by our AI providers,
see the OpenRouter, Microsoft and OpenAI privacy policies linked above.

For any privacy questions, contact us at: **<privacy@voxquieta.org>**

## Changes to This Policy

We will post any material changes to this page and update the "Last updated" date. Continued
use of the app after changes constitutes acceptance of the updated policy.
