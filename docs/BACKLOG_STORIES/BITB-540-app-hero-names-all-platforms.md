---
id: BITB-540
status: todo
priority: P2
kind: feature
milestone: R3
size: S
created: 2026-12-29
prs: []
follow_ups: []
depends_on: [BITB-539]
---

# BITB-540: The /app Hero Picture Names Every Platform

## Problem

`/app` uses `frontend/public/app-hero.png`, the Google Play feature graphic, as its hero. The picture's
own text says "11 languages · web and Android". Once BITB-539 announces the iPhone and iPad app, the
title says "now on iPhone, iPad and Android" right under a picture that says Android only. Found while
reviewing the BITB-539 mockups (2026-12-29); the owner kept the picture for BITB-539.

## Requirements

- A hero for `/app` whose text names no single platform, or names web, Android, iPhone and iPad.
- Same size and aspect ratio (1024×500), so the page layout and `heroAlt` are unchanged or updated in
  all 11 languages.
- The Google Play feature graphic itself is not changed (it stays right for the Play listing).

## Acceptance Criteria

- [ ] `/app` shows the new hero in both BITB-539 phases.
- [ ] `heroAlt` matches the picture in all 11 languages (existing i18n test).
- [ ] Owner step: approve the new picture.
