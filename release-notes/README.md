# User release notes ("What's new")

What users see after an update, in their own language: the web "What's new" popup, the Android
"What's New" sheet and the Google Play "What's new" field (BITB-175). The developer
`CHANGELOG.md` (release-please) is not shown to users any more.

One folder per release, one file per app language:

```text
release-notes/1.63.0/en.md
release-notes/1.63.0/it.md   … de es fr pt ar ru zh hi ko (all 11)
```

Rules (`python3 scripts/release_notes.py check` enforces them in CI):

- 3–5 lines, each a bullet (a dash and a space), in plain words a user understands: what they can now do, or what
  works again. No story ids (`BITB-…`), PR numbers, code, tool or provider names.
- At most 500 characters per file (the Play Store limit).
- Only `feature` and user-visible `fix` changes; `nfr` only when users notice it ("answers arrive
  faster"), never `chore` or `spike`.

## The App Store text

`release-notes/<version>/app-store.txt` is the English "What's New in This Version" of the iPhone and iPad
app (BITB-574). App Store Connect needs it for every update, and it is pasted by hand together with
*Submit for Review*. It has its own file because App Review rejects text that names other platforms.

- 1–5 bullets, English only (so is the listing), only what iPhone and iPad users notice. Never Android, Google
  Play or the Play Store; the check refuses them.
- Nothing visible on iPhone in this release: "- Bug fixes and improvements."
- At most 4000 characters. Required from 1.65.0 on.

The release tag's *iOS TestFlight* run shows the text and the build number on its Summary page.

Normally you do not write any of these files by hand: the *Draft user release notes* workflow opens a PR
with all of them once a release's milestone is done, for the owner to review (BITB-378).
How they are written, and when: `docs/RELEASE_PROCESS.md`, "Writing the user What's New".
A release without a folder shows no popup or sheet; Play gets a generic "Bug fixes and
improvements."
