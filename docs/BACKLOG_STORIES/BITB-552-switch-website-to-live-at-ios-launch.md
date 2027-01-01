---
id: BITB-552
status: todo
priority: P1
kind: feature
milestone: R3
size: XS
created: 2026-12-29
prs: [1558]
depends_on: [BITB-539, BITB-088]
---

# BITB-552: Switch The Website To Live At The iOS Launch

Follow-up of BITB-539, which shipped the "coming soon" announcement. The switch can only happen after Apple approves
the app, so the owner moved it out of R2 (2026-12-29). No code change is expected.

## Acceptance criteria

- [ ] Owner step: after App Review approves the app (BITB-088), set the GitHub variable `NEXT_PUBLIC_APP_STORE_URL`
      to the App Store link and `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL` to the banner end date, run **Actions > Build
      and Deploy to Azure > Run workflow** on `main` with `action: deploy`, `deploy_component: frontend`,
      `skip_build` unticked, and start a new frontend revision if that commit was already deployed
      (`docs/RELEASE_PROCESS.md`, "iOS launch day").
