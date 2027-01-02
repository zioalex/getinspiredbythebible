---
id: BITB-576
status: done
priority: P1
kind: chore
size: S
created: 2027-01-02
prs: [1599]
follow_ups: [BITB-577]
---

# BITB-576: The Deploy Drift Check Reports Drift When Production Is Up to Date

**Found by:** the backlog routine of 2027-01-02, run 53226751866 (*Prod Deploy Drift*).

## Problem

The `deploy-drift` job in `prod-deploy-drift.yml` (BITB-067) alerts when a merged change has not reached
production. It compares the running image tag with the newest commit on `main` that touched `api/` (or
`frontend/`) and requires them to be **equal**.

`azure-deploy.yml` tags both images with the commit it deploys, whatever that commit touched. Every deploy
of a later commit (a workflow, `deployment/`, `ios/`, or the other component) therefore looks like drift,
although the image contains the change:

| | Expected by the check | Running in production | Contained? |
| --- | --- | --- | --- |
| backend | `ccbf877c1ccb` | `2be40727482f` | yes |
| frontend | `b12a1150eaae` | `2be40727482f` | yes |

The check was red in every run from 2026-12-31 23:06 UTC to 2027-01-02 01:02 UTC. While it is red, Telegram
gets a repeat alert on every run that is at least 30 minutes after the last one, and a deploy that is really
stuck looks the same as the false alarm.

## Plan

1. New `scripts/monitor/check_deploy_drift.py`, like its two siblings there: a component is up to date when
   its expected commit **is the deployed commit or an ancestor of it**, and the deployed commit is on
   `main` (a branch deployed by hand can contain a commit and still revert it). Everything else keeps its meaning:
   the 45-minute grace period, the warning (not a failure) when the image or the history cannot be read, and
   the alert text. A tag that is not a commit SHA, or a commit unknown to the checkout, is drift.
2. `prod-deploy-drift.yml` runs the script instead of the inline shell. `fetch-depth: 0` stays: the ancestor
   test needs the full history.
3. Tests in `api/tests/test_deploy_drift_guard.py` against real temporary git repositories, plus workflow
   wiring checks.

## Acceptance criteria

- [x] A deploy of a later commit that contains the expected one is not drift (regression test that fails with
      the old equality rule).
- [x] An older deployed commit, a commit on another branch, an unknown commit and a non-SHA tag are drift
      once the expected commit is older than the threshold.
- [x] An expected commit younger than the threshold is not drift.
- [x] The workflow still writes the detail file that the Telegram step reads, and keeps the full checkout.
- [x] `deployment/README.md` describes the check.

## Out of scope

- Comparing with the release tag instead of `main`: BITB-396.

## Follow-ups

- BITB-577: the check stays green when it cannot read the running image.
