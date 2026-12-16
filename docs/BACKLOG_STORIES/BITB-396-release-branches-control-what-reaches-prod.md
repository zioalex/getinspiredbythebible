---
id: BITB-396
status: todo
priority: P2
kind: chore
size: XL
created: 2026-12-09
prs: [1400]
---

# BITB-396: Release Branches — the Owner Decides Exactly What Reaches Production, and When

## User story

As the owner, I want each product release (a milestone `R<n>`) to ship from its own release branch,
so that what runs in production and on Google Play is exactly what I put on that branch, and a pull
request merged early for a later release does not go out with this one.

## Problem (2026-12-09)

Today there is one branch, `main`, and two different "release" moments:

| What | When it reaches users today | Controlled by |
|---|---|---|
| Web app, API, Terraform, DB migrations | **every merge to `main`**, after *CI/CD - Test Application* passes and the `production` environment approval (`azure-deploy.yml`, `workflow_run` on `main`) | approving or not approving each deploy |
| Android app | the `v*` tag that release-please creates when a Release PR is merged (`android-publish.yml`) | merging the Release PR; Release Gate (BITB-367) |
| Release notes | the same Release PR | milestone (BITB-367/175) |

So:

1. A pull request for R3 merged while R1 is open is in the next Android release **and** goes to the
   production website at its next deploy. Milestones only change the notes and the gate.
2. The web app ships continuously, but the Android app ships in versions. The two can't be lined up.
3. There's no way to ship a fix to production without also shipping everything else merged since the
   last release.
4. Rollback means re-deploying an image by commit SHA by hand. There's no "previous release" to go back to.

## Target model (recommended)

```
main ──●──●──●──●──●──●──●──●──●──●──►   integration: every PR lands here first; never deploys prod
            \              \
             \              release/R2 ──●──●(backport)──► tag v1.65.0 ─► prod + Play
              release/R1 ──●(backport)──► tag v1.64.0 ─► prod + Play
                              └──●(hotfix)──► tag v1.64.1 ─► prod + Play
```

- **`main` is the integration branch.** All work still lands on `main` through a PR, with the same
  checks as today. A merge to `main` deploys nothing to production. (A staging environment fed from
  `main` is a separate decision, D5.)
- **One `release/R<n>` branch per milestone, cut from `main` at code freeze.** Code freeze means the
  owner decides R<n> is feature-complete. A workflow (`release-cut.yml`, `workflow_dispatch`, input
  `milestone` and an optional `sha`) creates the branch. From then on the branch only changes through
  PRs to it.
- **Only fixes go onto a release branch, and they go to `main` first.** Add the label `backport/R<n>`
  to the merged `main` PR. A workflow opens the cherry-pick PR against `release/R<n>`, and the owner
  merges it. A fix that only makes sense on the branch can be a direct PR to the branch, labelled
  `forward-port/skip` with a reason.
- **Something merged too early can be taken off the branch.** If a PR for a later milestone is already
  on `main` when R<n> is cut, the Release Gate lists it ("on this branch but milestone R3"). The owner
  either reverts it **on the release branch only** (`main` keeps it) or accepts it with a comment.
  This is what fixes "I merged an R3 PR before R1 shipped".
- **release-please runs on each `release/*` branch.** It opens the Release PR there:
  - The first release from `release/R1` is the next minor version (e.g. `1.64.0`); each hotfix after
    it is a patch (`1.64.1`, `1.64.2`).
  - `main` gets no Release PR.
  - After each release, a merge-back PR carries the `CHANGELOG.md` and `.release-please-manifest.json`
    from the branch to `main`.
- **Production deploys from release tags.** `azure-deploy.yml` builds and deploys the tagged commit
  when a `v*` tag is pushed. The `production` approval stays. `android-publish.yml` is already
  tag-driven. Web and Android now ship the same version at the same time.
- **Rollback re-deploys the previous tag.** It's a manual run of `azure-deploy.yml` with input `tag`,
  replacing `image_tag`; the images already exist in ACR. The DB isn't downgraded (see D4).

## Decisions for the owner

| # | Decision | Recommendation | Why |
|---|---|---|---|
| D1 | When is `release/R<n>` cut? (a) at code freeze, (b) when the milestone opens, with PRs targeting it | **(a) at freeze**, plus reverting on the branch for anything early | One active release branch at a time; PRs keep targeting `main`; (b) means every PR picks a base and things get merged forward all the time |
| D2 | Should a fix go to `main` first and then be cherry-picked to the branch? | **yes** (backport label) | A fix can't be lost in the next release; it's the common practice (Kubernetes, Grafana) |
| D3 | Should `main` stop deploying to production? | **yes, as soon as phase 2 lands** | Otherwise the branches control Android only |
| D4 | DB migrations | **expand/contract only**: a migration must work with the code of the previous release | Rollback re-deploys the old image on the new schema; backports with migrations stay in chain order |
| D5 | Staging environment fed from `main` | **separate story, later**: costs money (an extra Container App pair and a DB) | Phase 1–3 work without it; PR builds and the Terraform plan already validate |
| D6 | Version per milestone | **minor per milestone, patch per hotfix** | Matches release-please's `feat` → minor, `fix` → patch |
| D7 | Who may merge into `release/*`? | **only the owner** (ruleset: no bypass for others; same required checks as `main`) | Controlling the branch is the whole point |

## Plan (four PRs, each one names BITB-396; the process keeps working after each)

### Phase 1: CI runs on release branches (no behaviour change)

The workflows that trigger only on `main` must also run on `release/**`, or the tag gates have nothing
to check. Add `release/**` to `push`/`pull_request` branches in:

- `test_update.yml` (*CI/CD - Test Application*), `android-ci.yml`, `android-compose-tests.yml`
- `scripts-tests.yml`, `parity-ci.yml`, `backlog.yml`, `pre-commit.yml`, `commitlint.yml`
- `pr-kind.yml`, `story-id-check.yml`, `az-lint.yml`, `opencode-ci.yml` (if its paths are touched)
- `azure-deploy.yml`: the PR build-and-plan path only; no deploy yet

Also:

- **Ruleset `release branches`** for `refs/heads/release/*`: PR required; required checks the same as
  `main` (Lint Commit Messages, Lint PR Title (strict), Pre-Commit Hooks); no force-push, no deletion;
  owner-only merge.
- **`auto-update-prs.yml`** also updates PRs whose base is `release/*`.
- **Test:** cut a throwaway `release/R0-test` and open a no-op PR to it. Every required check runs; then
  delete the branch.

### Phase 2: Cut, backport and release per branch

- **`release-cut.yml`** (`workflow_dispatch`: `milestone` such as R2, optional `sha`):
  - Refuses if `release/R<n>` already exists, or if the milestone isn't the current one
    (`release_notes.py github-milestone`).
  - Creates the branch, comments the cut point on the milestone, and posts the list of commits on the
    branch whose stories belong to a *later* milestone (the "too early" list).
- **`backport.yml`:** on a merged PR with label `backport/R<n>`, or when the label is added after the
  merge:
  - Cherry-picks the squash commit onto a new branch `backport/R<n>/<pr>` and opens a PR to
    `release/R<n>` titled like the original (`fix(api): … (BITB-NNN)`), with a link back.
  - A conflict opens a draft PR with the conflict listed, or comments on the source PR.
  - Use a pinned, maintained action (e.g. `korthout/backport-action`, reviewed and pinned by SHA) or a
    small script; don't push to `main`.
- **`release-please.yml`:**
  - Trigger on `push` to `release/**`, and stop running on `main`.
  - Pass `target-branch: ${{ github.ref_name }}`. Release PR branch name:
    `release-please--branches--release/R<n>`; update the prefix checks in `pr_kind.py`,
    `release-gate.yml` and `user-release-notes.yml`.
  - Version: a fresh branch's first Release PR must be the next **minor**. Set `release-as` when the
    branch is cut, or make sure a `feat` is in range; test both.
- **Merge-back:** after `release_created`, open a PR from the release tag to `main` carrying only
  `CHANGELOG.md` and `.release-please-manifest.json`. Label it `release/merge-back`; PR Kind skips it
  like the other automation PRs.
- **`release-gate.yml`** on a `release/R<n>` Release PR:
  - Gates on *that* branch's milestone (from the branch name), not "the lowest open milestone".
  - Adds the "too early" list: commits on the branch whose story milestone is later than R<n>.
  - The gate passes only when that list is empty or every entry has been accepted with a
    `release/accept-early` comment line.
- **`user-release-notes.yml` and `release_notes.py`:** draft on the branch's Release PR; the What's
  New PR targets the release branch (and the merge-back brings `release-notes/<version>/` to `main`).
- **`pr_kind.py`:**
  - Warns when a PR to `main` carries a milestone later than the current one ("ships with the next
    release branch cut unless it is reverted there").
  - Fails when a PR to `release/R<n>` names a story from a different milestone, unless the PR is a
    backport of a `fix`/`nfr` hotfix.

### Phase 3: Production deploys from release tags

- **`azure-deploy.yml`:**
  - Stop the `workflow_run`-on-`main` deploy.
  - Deploy on `push: tags: v*`: wait for *CI/CD - Test Application* green on the tagged commit (the same
    wait `android-publish.yml` already does), then build, plan, approve `production`, migrate and deploy.
  - `workflow_dispatch` takes a `tag` for rollback, and keeps `image_tag` for emergencies.
  - Keep `concurrency.cancel-in-progress: false` (BITB-096/097).
- **Terraform** is applied only from tags.
  - An infra change on `main` waits for the next release, or is backported like a fix.
  - Add a scheduled plan-only run against the latest tag. If it shows a diff, someone changed Azure
    outside Terraform.
- **`prod-deploy-drift.yml`:** compare the running image tags with the **latest release tag**, not the
  newest `main` commit. Otherwise it alerts on every merge to `main`.
- **`prod-browser-smoke.yml` / `prod-monitor.yml`:** check their tests don't assume `main` == prod
  (for example, the BITB-067 selector problem).
- **Alembic:**
  - A CI check (`alembic heads` == 1) on `main` and `release/**`.
  - A `backport.yml` check: a backported migration whose `down_revision` isn't on the release branch
    fails with "backport the earlier migration first".

### Phase 4: Docs and process

- **`docs/RELEASE_PROCESS.md`:** a new section "Release branches" (cut, backport, too-early revert,
  hotfix, rollback, merge-back) that replaces the `main`-centric parts. `release/hotfix` becomes "PR to
  the release branch" and the label is retired.
- **`AGENTS.md`:**
  - Agents never open PRs to `release/*` except backports the workflow made.
  - A story's PR still targets `main`.
  - Migrations follow expand/contract.
- **Docs and backlog:** add D1–D7 to `docs/backlog/LEGEND.md` / `docs/ROADMAP.md` where relevant.
  Close BITB-380 items that the new flow replaces.
- **Owner run-through:** the first release on the new model (pilot below), with a checklist in the PR.

## Pilot

- The first milestone that starts after phases 1–3 merge (expected: R2) is released with
  `release-cut.yml`.
- R1 still ships the current way (Release PR on `main`, #1376) unless phases 1–3 are done first.
- Before the pilot, do one dry run on a throwaway `release/R0-test`:
  - cut it;
  - backport one doc-only commit;
  - make release-please open a Release PR on it;
  - don't merge it; then delete the branch and PR.

## Acceptance criteria

- [ ] Merging a PR to `main` deploys nothing to production and creates no Release PR.
- [ ] `release-cut.yml` creates `release/R<n>` and reports commits that belong to a later milestone.
- [ ] Labelling a merged `main` PR `backport/R<n>` opens a cherry-pick PR to `release/R<n>` with all
      required checks running; a conflict opens a draft or comments instead of failing silently.
- [ ] The Release PR is opened on `release/R<n>`; merging it tags `v<version>`, deploys the same commit
      to Azure (after the `production` approval) and publishes the same version to Play.
- [ ] The Release Gate on a branch blocks while the branch's milestone has open stories, or while
      commits from a later milestone are on the branch and not accepted.
- [ ] A hotfix on `release/R<n>` after release produces `v<x.y.z+1>` without anything from `main`.
- [ ] Re-deploying the previous tag through `workflow_dispatch` works (rollback rehearsal on the pilot).
- [ ] The merge-back PR keeps `main`'s `CHANGELOG.md` and manifest in sync; the next branch cut picks
      the right next minor version.
- [ ] `prod-deploy-drift.yml` compares against the latest release tag and stays quiet after a `main`-only
      merge.
- [ ] `alembic heads` == 1 is enforced on `main` and `release/**`.
- [ ] `docs/RELEASE_PROCESS.md` and `AGENTS.md` describe the new flow; the `release/hotfix` label is
      retired.

## Risks

| Risk | Mitigation |
|---|---|
| A fix is merged to `main` but never backported, so the release still has the bug | The Release Gate lists `fix` PRs merged to `main` after the cut that have no backport label or PR ("not backported: …"); the owner decides each one |
| Diverging Alembic chains (a backport adds a migration whose parent is only on `main`) | `alembic heads` check plus a backport check on `down_revision`; expand/contract migrations (D4) |
| Terraform on a release tag undoes an infra change already applied from somewhere else | Terraform only ever applies from tags (phase 3); the scheduled plan shows drift |
| release-please computes a wrong version on a fresh branch (it only sees the branch history) | Set `release-as` at cut time; test on the dry-run branch |
| More moving parts for a one-person team | One active release branch at a time (D1); backports are one label; a hotfix is the same as a backport |
| Longer time from merge to production | Expected: the price of control. An urgent fix is a backport plus Release PR merge, in minutes once CI is green |

## Out of scope

- A staging environment (D5): a separate story with a cost estimate.
- Feature flags: still useful for big features that need to land on `main` early. Separate story if
  wanted.
- Changing Play tracks or the Play promotion flow (`android-promote.yml` stays as is).
