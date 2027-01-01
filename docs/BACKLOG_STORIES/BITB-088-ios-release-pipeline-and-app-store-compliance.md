---
id: BITB-088
status: done
priority: P3
kind: feature
milestone: R2
size: L
rank: 260
created: 2026-07-29
prs: [1545, 1581, 1583, 1594]
follow_ups: [BITB-564, BITB-573]
depends_on: [BITB-087]
---

# BITB-088: iOS Release Pipeline & App Store Compliance — From TestFlight to the Store

**Migration note (2026-11-13, status):** (blocked on BITB-087)
**Migration note (2026-11-13, size):** (3–5 days, plus App Review latency outside our control)
**Part of:** the iOS delivery plan — Stage 5 of BITB-084 → BITB-085 → BITB-086 → BITB-109 → BITB-087 → **BITB-088**.

## User Story

**As an** iPhone user, **I want** to install Vox Quieta from the App Store, **so that** I can get it
the way I get every other app instead of being handed a TestFlight invite.

**As the** maintainer, **I want** iOS releases to be as automated as Android's, **so that** a second
store does not double the manual work of every release.

## Why This Is Separate From BITB-087

Android's app and Android's *release machinery* were separate efforts, and the machinery turned out
to be the fiddlier half: `.github/workflows/android-publish.yml` (tag-triggered, with a version-sanity
gate and a wait-for-green-CI gate), `android-promote.yml`, `android/fastlane/`, and a whole
Console-only compliance checklist that needed its own home in the repo
(`docs/android/play-console-compliance.md`, written precisely because that work "otherwise has no
home in the repo and is easy to lose track of"). iOS needs the same three things, and lumping them
into the app story is how they get skipped.

## Part A — Build & publish automation

Mirror the Android pipeline's shape so there is one release mental model, not two.

- **`.github/workflows/ios-publish.yml`**, tag-triggered on `v[0-9]+.[0-9]+.[0-9]+`, exactly like
  `android-publish.yml`, plus a `workflow_dispatch` with a TestFlight-vs-App-Store track input and a
  `validate` dry-run option.
- **Version comes from `.release-please-manifest.json`**, not from a hand-edited Xcode setting.
  Android already does this — `android/app/build.gradle.kts` reads the manifest and falls back to a
  literal only when it is missing. Copy that discipline: `MARKETING_VERSION` from the manifest,
  `CURRENT_PROJECT_VERSION` from the CI run number or an epoch timestamp (Android uses an epoch
  timestamp for `versionCode`). **Do not create `vX.Y.Z` tags by hand** — release-please owns them
  (`docs/RELEASE_PROCESS.md`), and the same tag that triggers `android-publish.yml` will now trigger
  this one.
- **Reuse the tag-gate logic** from `android-publish.yml`: assert the tag matches the manifest
  version, and wait for iOS CI on the target commit to be green before uploading. A release that
  publishes over a red build is the failure mode that gate exists to prevent.
- **fastlane** at `ios/fastlane/`, mirroring `android/fastlane/`, for build + upload. Signing per
  BITB-085's recorded strategy; if `match` is chosen, the certificate repo and its access are part of
  this story, not an afterthought.
- **Build number continuity:** BITB-087 slice 4 uploaded builds numbered run number * 10 + run
  attempt (about 350). A release tag waits in a gate for iOS CI, so a run-number would be fixed
  before a later push to `main` could upload above it. Since BITB-088 the number is the Unix time
  when the macOS job starts, which is above every earlier upload and rises with every re-run.
- **Fail closed on missing secrets**, the way the Android release signing config does: non-signing
  tasks (build, test, lint) must keep working locally without any Apple credentials, and only an
  actual publish attempt may fail for missing secrets.
- **`docs/RELEASE_PROCESS.md`** updated: one tag now fans out to two stores. Say what happens if one
  succeeds and the other fails, because it will.

## Part B — Privacy & compliance (the part that gets apps rejected)

- **`PrivacyInfo.xcprivacy`** privacy manifest in the app target, plus manifests from any third-party
  SDK. If BITB-087 shipped analytics as NoOp-only, this stays minimal — that is the point of having
  made that choice there.
- **App Privacy ("nutrition label") answers** in App Store Connect, derived from the **already-agreed
  Play Data safety answers** rather than re-reasoned from scratch. Per
  `docs/android/play-console-compliance.md`, the settled position is: chat message text **is shared
  with third-party AI processors** (OpenRouter, Azure OpenAI) to generate and safety-screen
  responses (the PR #900 disclosure), and **no location data is collected**. The two stores must not
  end up telling users different stories about the same backend. (Updated by BITB-532: a typed church
  place counts as Coarse Location; the answers are in `docs/ios/app-store-compliance.md`.)
- **Age rating questionnaire.** Two things to answer honestly rather than optimistically: the app
  discusses grief, violence, and death **in a biblical context** (this is the same tension BITB-020
  solved for the content filter — "David killed Goliath" must not be treated as violent content),
  and the answers are **generated by an LLM**. Apple scrutinises apps whose primary content is
  model-generated, so the review notes must state plainly that the app runs pre-generation content
  safety (Llama Guard 3 via OpenRouter, per BITB-020 / `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md`), that
  `CONTENT_SAFETY_ENABLED` is on in production, and that there is no user-to-user content and no
  user-generated content surface at all.
- **Export compliance:** the app uses only standard HTTPS, so `ITSAppUsesNonExemptEncryption = false`
  belongs in `Info.plist` to stop every upload asking.
- **Guideline 4.2 (minimum functionality)** pre-empted in the review notes: list the native
  capabilities — offline conversation history, native streaming chat, system-integrated
  light/dark and Dynamic Type, 11 localizations — rather than waiting for the reviewer to decide the
  app is a website.
- **No account, no IAP, no ads, no tracking, no permissions.** Say all of it in the review notes; it
  is the shortest path through review, and it is true (`AndroidManifest.xml:5-6` requests only
  `INTERNET` and `ACCESS_NETWORK_STATE`).
- **No donate link** — BITB-085's recorded decision. Apple's donation rules (Guideline 3.2.1(vi))
  are materially stricter than the Play carve-out BITB-074 relies on, so the Ko-fi entry point stays
  off iOS until someone deliberately revisits it.
- **China mainland is excluded from distribution** (owner decision, 2026-12-28). Deselect it under
  App Store Connect → Pricing and Availability; every other storefront stays, and Chinese stays an
  app language. Reasons:
  - **Religious content permit:** Apple requires an Internet Religious Information Permit
    ([reference](https://developer.apple.com/help/app-store-connect/reference/app-information/app-and-compliance-information)).
    Per unofficial translations, Chinese rules bar foreign organizations and individuals from
    providing these services. Removing the AI chat would not change this.
  - **AI declaration and Security Assessment:** Apple names AI chatbots and distributing
    AI-generated content as triggers, and asks for the model's Chinese filing number, its owner's
    authorization, and a passed assessment with a sealed report
    ([Apple](https://developer.apple.com/help/app-store-connect/manage-compliance-information/view-china-mainland-compliance-information)).
    We know of no such filing for the models we use.
  - An ICP filing number and a book publishing permit may also be needed.

  Apps already in that storefront need verified declarations by 2027-01-31 to stay there. Revisit
  only with advice from a Chinese lawyer.
- **`docs/ios/app-store-compliance.md`** — the running checklist of App-Store-Connect-only items,
  modelled on `docs/android/play-console-compliance.md` including its "check off and archive, don't
  delete" discipline, so future Apple policy waves have a home in the repo.

## Part C — Store listing

- **Metadata under `ios/fastlane/metadata/`**, mirroring the Android layout
  (`title.txt`, `short_description.txt`, `full_description.txt`, `changelogs/`, `images/`).
  **English-only for v1** — that is exactly what Android ships today
  (`android/fastlane/metadata/android/` contains only `en-US`), and inventing an 11-locale store
  listing for the second platform first is scope nobody asked for. The app's own 11 localizations
  still show up in App Store Connect's "Languages".
- **Screenshots** for the required iPhone display sizes. Android captured 9 screens into
  `android/play_store_assets/screenshots/` — reuse the same scene list so the two listings tell one
  story, but capture them natively (do not upscale Android frames).
- **Reuse the existing store copy** in `android/fastlane/metadata/android/en-US/` as the base,
  adjusting platform-specific wording only. Two hand-written descriptions of the same app will drift.
- **Per-release "What's New"** should come from the same changelog source the rest of the repo uses
  (`CHANGELOG.md` → `frontend/public/changelog.json` via
  `frontend/scripts/extract-latest-changelog.mjs`, and Android's `changelogs/`), not be retyped.

## Part D — Tell people it exists

- `/app` page (`frontend/src/app/[locale]/app/page.tsx`) gains the App Store badge and drops the
  iOS "Add to Home Screen" fallback from BITB-084 to a secondary position. The i18n keys
  `App.ctaButton` ("Get it on Google Play") and `App.ctaSub` ("Free on Android") are
  **Android-specific in all 11 locales** and must become platform-aware — this is 11 locales × a few
  keys, so budget for it.
- Footer, README, `docs/ROADMAP.md`, and `docs/ARCHITECTURE.md` updated to describe iOS as shipped.
- `docs/BACKLOG.md`: BITB-012's *Out of Scope* line "iOS app (future consideration)" is now
  historical — leave the story's text intact (it is a `Done`-adjacent record) but ensure the iOS
  stories are the live pointer.

## Progress (2026-12-30)

Slice 1 (listing and compliance text): English metadata in `ios/fastlane/metadata/en-US/`, the review notes in
`ios/fastlane/metadata/review_information/notes.txt`, the age-rating reasoning and the owner checklist in
`docs/ios/app-store-compliance.md`, and `scripts/test_ios_store_metadata.py` pinning Apple's field limits. Already
shipped earlier: `PrivacyInfo.xcprivacy` and the encryption flag (BITB-532), screenshots workflow (BITB-536), the
website badge phase (BITB-539), TestFlight upload on every push to `main` (BITB-087).

Slice 2 (PR 1583): the same `ios-testflight.yml` also runs on release tags (no separate `ios-publish.yml`, so
there is one build-number rule). A `gate` job checks the tag against `.release-please-manifest.json` and waits for
iOS CI on the tagged commit; the app version is the manifest's; the build number is the Unix time; the two-store
section is in `docs/RELEASE_PROCESS.md`. It is not proven by a real tag run yet, which is why the first two
criteria below stay open. The only manual step per release is *Submit for Review* in App Store Connect.

## Acceptance Criteria

Closed 2027-01-01 with the App Store approval and the publish pipeline merged (PR 1583). The four items below that
only a live release or the deployed website can prove moved to BITB-573; they are not dropped.

- [ ] *Moved to BITB-573 (proven only by the first real tag run).* Pushing a `vX.Y.Z` tag produces a TestFlight build with no manual Xcode step.
- [x] The publish workflow refuses to upload when the tag and `.release-please-manifest.json`
      disagree, and when iOS CI on that commit is not green. (`gate` job in `ios-testflight.yml`, PR 1583; pinned by
      `scripts/test_ios_testflight.py`, including a shell simulation of the wait loop)
- [x] A local `xcodebuild` test/build run succeeds with **no** Apple credentials present. (`app-tests` in `ios-ci.yml` builds unsigned with empty config placeholders, BITB-087)
- [x] `PrivacyInfo.xcprivacy` present and consistent with the App Privacy answers in App Store
      Connect, which are in turn consistent with the Play Data safety answers. (entered in App Store Connect by the owner, 2026-12-30; manifest pinned by `scripts/test_ios_privacy_manifest.py`)
- [x] `ITSAppUsesNonExemptEncryption` set; uploads stop prompting for export compliance. (set in `ios/project.yml`; BITB-087 slice 4)
- [x] Review notes cover: no account, no IAP/ads/tracking, no permissions, LLM content-safety
      pipeline, and the Guideline 4.2 native-capability list. (`ios/fastlane/metadata/review_information/notes.txt`, pasted into App Store Connect by the owner, 2026-12-30)
- [x] Age rating questionnaire completed, with the reasoning recorded in
      `docs/ios/app-store-compliance.md` (not just answered in the web form and forgotten). (answered by the owner, 2026-12-30; the rating itself is still to be recorded in the doc)
- [ ] *Moved to BITB-573 (owner checks screenshots and links).* Store listing live: metadata, screenshots for all required iPhone sizes, support and privacy
      policy URLs pointing at `voxquieta.org`.
- [x] Owner step: China mainland deselected in App Store Connect → Pricing and Availability. (owner, 2026-12-30)
- [x] **App approved and downloadable from the App Store.** (owner, 2027-01-01: live at `https://apps.apple.com/app/vox-quieta/id6848645007`)
- [ ] *Moved to BITB-573 (the variable is set, the website needs its deploy and a re-check).* `/app` shows the App Store badge to iOS visitors in all 11 locales, and the Play badge is
      unchanged for everyone else.
      Checked 2027-01-01 against the live site: all 11 locales still say "iPhone and iPad coming soon" and carry
      no App Store link, because the switch is unset. Owner step: set the repository variable
      `NEXT_PUBLIC_APP_STORE_URL` to `https://apps.apple.com/app/vox-quieta/id6848645007` (Settings > Secrets and
      variables > Actions > Variables), then redeploy the frontend (BITB-539). Re-check the 11 locales afterwards.
- [x] `docs/ios/app-store-compliance.md` exists with the Console-only checklist, and
      `docs/RELEASE_PROCESS.md` documents the two-store tag fan-out.
- [x] A rejection, if it happens, is recorded in the compliance doc with what changed — the paper
      trail matters more than the pass. (No rejection happened: approved on the first review, owner 2027-01-01.)
- [x] Owner step: before the first release tag, restrict who can create, move or delete `v[0-9]*.[0-9]*.[0-9]*`
      tags (*Settings > Rules > Rulesets*, target tags, restrict creations, updates and deletions; bypass for
      the admin role of release-please's token) and check that `RELEASE_PLEASE_TOKEN` still creates the tag.
      A tag run uses the workflow file of the tagged commit, so this protects the signing secrets. (owner, 2026-12-31; ruleset `release tags` read back over the API: tag target, the pattern, creation/update/deletion/non-fast-forward, admin role bypass, active. `RELEASE_PLEASE_TOKEN` creating the tag is still to be seen at the next release.)
- [x] Owner step: add the tag rule `v[0-9]*.[0-9]*.[0-9]*` next to the branch rule `main` in *Settings >
      Environments > testflight > Deployment branches and tags*, or the tag run is refused. (owner-reported, 2026-12-31; the API for environments is not readable from the agent sandbox)
- [ ] *Moved to BITB-573 (first live release).* Owner step: after the first release tag, check the Actions run (gate green, upload green), then press
      *Submit for Review* in App Store Connect. That is the only manual step per release.

## Follow-ups

- BITB-564: main uploads fail once their version is approved (owner decision pending).
- BITB-573: prove the release pipeline on the first live tag, and the website badge after its deploy (the four
  criteria above marked *moved to BITB-573*).

## Tests to Add

- Frontend: extend `frontend/src/app/[locale]/app/page.test.tsx` for the App Store badge branch, and
  the parametrized i18n test for the new/changed `App.*` keys across all 11 locales.
- CI: a dry-run (`validate`) publish path that exercises the workflow without committing a store
  edit — `android-publish.yml` already has this and it is the only safe way to test a publish
  pipeline.
- A test (or CI assertion) that the version the iOS build reports matches
  `.release-please-manifest.json`, mirroring the Android version-sanity gate.

## Files Likely to Change

| File | Change |
|---|---|
| `.github/workflows/ios-publish.yml` | **New** — tag-triggered TestFlight/App Store upload |
| `ios/fastlane/` | **New** — Fastfile, Appfile, metadata tree |
| `ios/.../Info.plist` | `ITSAppUsesNonExemptEncryption` |
| `ios/.../PrivacyInfo.xcprivacy` | **New** |
| `docs/ios/app-store-compliance.md` | **New** — Console-only checklist |
| `docs/RELEASE_PROCESS.md` | Two-store tag fan-out |
| `frontend/src/app/[locale]/app/page.tsx` + `messages/*.json` (11) | App Store badge, platform-aware CTA keys |
| `README.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md` | iOS described as shipped |

## Out of Scope

- China mainland distribution (see the decision in Part B).
- App Store **Search Ads** or any paid promotion.
- Localizing the store listing beyond English (matches the current Android listing).
- Automated screenshot generation (fastlane `snapshot`) — nice, but not before the first release.
- Tier 2 app features from BITB-087.
- Promotion automation between TestFlight and production. Android has `android-promote.yml`; add the
  iOS analogue once there is a release cadence to automate.

## Related

- **BITB-087** — the app this ships.
- **BITB-085** — the signing strategy, bundle id, and donation decision this depends on.
- **BITB-012** — the Android-to-production story this mirrors, including its unchecked Console items.
- **BITB-020** / `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md` — the content-safety story the age rating and
  review notes rest on.
- **BITB-074** — the donation link that must stay off iOS.
- `docs/android/play-console-compliance.md` — the template for Part B's checklist.
