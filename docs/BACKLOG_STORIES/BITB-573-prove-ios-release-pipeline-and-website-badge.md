---
id: BITB-573
status: todo
priority: P2
kind: chore
size: S
created: 2027-01-01
prs: [1594]
depends_on: [BITB-088]
---

# BITB-573: Prove the iOS Release Pipeline on the First Live Tag, and the Website Badge After Its Deploy

## Problem

BITB-088 closed on 2027-01-01 with the first App Store version approved (live at
`https://apps.apple.com/app/vox-quieta/id6848645007`) and the tag-triggered TestFlight upload merged (PR 1583).
Four of its criteria can only be proven by something that had not happened yet, so they moved here instead of
being dropped:

1. **The pipeline on a real tag.** `ios-testflight.yml` now also runs on a `vX.Y.Z` tag: a `gate` job checks the tag
   against `.release-please-manifest.json` and waits for iOS CI, then the upload job archives with the manifest
   version and a Unix-time build number. It is unit-tested and simulated but never ran on a real tag. The one-time
   setup is done (tag ruleset `release tags` read back over the API; the `testflight` environment tag rule is
   owner-reported), and whether `RELEASE_PLEASE_TOKEN` still creates the tag through the ruleset is unseen.
2. **Store listing.** The description on the live page matches `ios/fastlane/metadata/en-US/description.txt`
   character for character (checked 2027-01-01). Screenshots for all required iPhone sizes and the support and
   privacy URLs were not checked.
3. **Website badge.** On 2027-01-01 all 11 locales of `https://voxquieta.org/<locale>/app` still said "iPhone and
   iPad coming soon" and carried no App Store link. The owner has since set the repository variables
   `NEXT_PUBLIC_APP_STORE_URL` and `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL`; they are baked in at build time, so the
   site changes only after a deploy that started after that. A `main` deploy was waiting for approval in the
   `production` environment with a newer one queued behind it.
4. **Submit for Review** for the first release that goes through the tag pipeline: the only manual step per release.

## Acceptance criteria

- [ ] Owner step: the next release-please PR merges, and the `vX.Y.Z` tag appears (the ruleset did not block
      release-please's token). If it did not, add the token's owner to the ruleset's bypass list.
- [ ] The tag's `iOS TestFlight` run: `gate` green, upload green, a build with the manifest version and a Unix-time
      build number in App Store Connect. Record the run link here.
- [ ] Owner step: press *Submit for Review* for that build.
- [ ] Owner step: screenshots for all required iPhone sizes, and the support and privacy URLs, are correct on the
      live listing.
- [x] After the website deploy, `/app` shows the App Store badge to iOS visitors in all 11 locales and the Play badge
      is unchanged for everyone else (agent re-check of the live pages; the same check that showed "coming soon").
      Checked 2027-01-01 after the `workflow_dispatch` frontend deploy (run 53134410952; its build log shows both
      variables set): all 11 locales serve the App Store link and Smart App Banner, none says "coming soon", and a
      headless browser as an iPhone, an Android phone and a desktop sees one App Store badge and one Play badge on
      every one of them (both badges show for everyone; the Play badge did not change). Note the first deploy
      (10:16 UTC) had built with both variables empty, which is why the site did not change at first.
- [x] The homepage banner shows and ends on the date set in `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL`. (shows in all 11 locales on 2027-01-01 with the launch text; the build log has `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL=2027-03-31`; the end date itself takes effect after that day)

## Out of Scope

- BITB-564 (main uploads failing once a version is approved): its own story, owner decision pending.
