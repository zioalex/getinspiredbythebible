# Contributing

## CI pipelines and path filters

Most workflows are path-filtered so they only run when relevant files change:

| Workflow             | Runs when these paths change                                                      |
| -------------------- | -------------------------------------------------------------------------------- |
| `android-ci.yml`     | `android/**`, `tests/**`, `.github/actions/android-gradle-cache/**`, the workflow |
| `azure-deploy.yml`   | `api/**`, `frontend/**`, `scripts/**`, `deployment/**`, the workflow file        |
| `test_update.yml`    | `api/**`, `frontend/**`, `docker-compose*.yml`, `scripts/**`, the workflow file  |
| `pre-commit.yml`     | every PR (lints docs, configs, and code)                                          |
| `commitlint.yml`     | every PR (lints commit messages)                                                  |
| `story-id-check.yml` | `docs/BACKLOG_STORIES/**`, `scripts/check_story_ids.py`, the workflow file        |
| `parity-ci.yml`      | `api/**`, `docs/parity/**`, `scripts/export_openapi.py` + its test, the workflow file |
| `az-lint.yml`        | `.github/workflows/**`, `.github/actions/**`, `scripts/**`, `deployment/**/*.sh`, `deployment/**/*.tf`, `.python-version`, `Makefile`, `api/**/*.py` |

A PR that changes **only** files under `docs/` (e.g. a backlog story) will skip
`android-ci.yml`, `azure-deploy.yml`, and `test_update.yml`. Only `pre-commit.yml`,
`commitlint.yml`, and — when it touches `docs/BACKLOG_STORIES/` — `story-id-check.yml`
will run (or, for `docs/parity/`, `parity-ci.yml`: its hard stale-artifact gate +
export-script tests and the warn-only breaking-change report via the official
`oasdiff/oasdiff-action` — see `docs/parity/README.md`).

### Scheduled workflows (BITB-304)

Four workflows run on a schedule (and by hand via *Run workflow*), never on pull requests:

| Workflow                        | Schedule                         | What it does |
| ------------------------------- | -------------------------------- | ------------ |
| `model-existence-probe.yml`     | Mondays 06:17 UTC                | Runs `scripts/check_configured_models.py`: every model ID configured in `api/config.py`, `api/providers/llama_guard.py`, `api/providers/claude.py` and `deployment/variables.tf` must exist in OpenRouter's public `/api/v1/models` list; the Claude default is checked against Anthropic's `/v1/models` only when the optional `ANTHROPIC_API_KEY` secret is set (otherwise reported as skipped). No completion calls. Exit 1 = ID missing (a model was retired: fix the config), exit 2 = network/HTTP error (re-run). |
| `dependency-majors-report.yml`  | 1 Jan/Apr/Jul/Oct, 07:23 UTC     | Runs `scripts/report_dependency_majors.py`: writes a table of direct dependencies in `api/requirements.txt` and `frontend/package.json` whose latest major is ahead to the job summary. Report only, never fails on "behind", no GitHub Issue: file follow-up stories from it. Dependabot keeps ignoring majors. |
| `acr-purge.yml`                 | Sundays 03:23 UTC                | BITB-372: `acr purge` via `az acr run` on `bible-backend` / `bible-frontend`: every tag newer than 14 days is kept, and of the older tags only the newest 10 per repo are kept (`--ago 14d --keep 10`); the rest and untagged manifests are deleted. The tags of the images running in the backend/frontend Container Apps are locked first (so purge skips them) and unlocked in an `if: always()` step; the job fails if it cannot read the deployed images. Manual runs have a `dry_run` input (default true); scheduled runs delete. Needs the `ARM_*` and `TELEGRAM_*` secrets; the deploy SPN (Contributor) already has the required ACR Tasks/metadata permissions. Side effect: `skip_build` rollbacks can only target tags newer than 14 days plus ~10 older ones. |
| `db-firewall-cleanup.yml`       | Daily 05:00 UTC                  | BITB-468: deletes stale temporary Postgres firewall rules: `gha-*` (per-runner deploy rules) older than 6 hours and `ClientIPAddress_*` (portal-created) older than 7 days (manual runs take `max_age_days`). Needs the `ARM_*` secrets. |

Run the first two locally: `python3 scripts/check_configured_models.py` (set `ANTHROPIC_API_KEY` to include
the Claude check) or `python3 scripts/report_dependency_majors.py`. Their tests are
`scripts/test_check_configured_models.py` and `scripts/test_report_dependency_majors.py`.

### Android Gradle cache (BITB-492)

Every Android job that runs Gradle calls `.github/actions/android-gradle-cache` after
"Set up JDK 17". Do not use `setup-java`'s `cache: gradle`. It gave all jobs one key, so most
libraries were downloaded again on every run and Maven Central answered `429`.

The action caches the files Gradle downloaded, the Gradle wrapper and the Robolectric Android jars.
Each scope has one job that saves it. All other jobs only restore it (`save: "false"`).

| Scope | Saved by (`android-ci.yml`) | Restored only by |
| ----- | --------------------------- | ---------------- |
| `unit` | `unit-tests` | `android-compose-tests.yml` |
| `lint` | `lint` | |
| `compile` | `compile-check` | |
| `emulator` | `instrumented-tests` | `api-compatibility` |
| `build` | `build` | `android-publish.yml`, `android-debug.yml`, `android-dependency-check.yml` |

A run on `main` saves the caches. A pull request saves only when it finds no cache for the scope.
`build` is saved with `fresh: "true"`, so jars that were upgraded away do not stay in it: the nightly
CVE scan reads them. Until `main` has saved a new `build` cache, the scan still sees the older one.
On `main` the `build` job makes no release bundle, so what only a release build needs is still
downloaded by `android-publish.yml` and by pull requests.

The scan does not rely on the cache (BITB-530). It downloads the libraries of the release build itself
(`scripts/android_release_libraries.init.gradle`) and runs `assembleDebug` for the build tools, then
`scripts/check_android_scan_inputs.py` fails the job if a release library is not in the scanned
directory or there are too few. If that check fails, fix the dependency resolution. Lower
`MIN_LIBRARIES` only after removing libraries on purpose.

When you add an Android job:

- Call the action with the scope that fits best and `save: "false"`.
- If the job needs many libraries of its own, give it a new scope and let it save. A matrix job
  must not save.
- Add it to the table. `scripts/test_android_gradle_cache.py` fails if a job runs Gradle without
  the action or if a scope does not have exactly one saver.

GitHub removes caches when the repository passes 10 GB, so a job must also work without one. The action
makes Gradle try Google's mirror of Maven Central first, in every job, the Google Play release included.
A file the mirror lacks still comes from Maven Central. Robolectric uses only the mirror. What Gradle
downloads is checked, see below. If the mirror is down, remove the step "Use the Maven Central mirror".

### Android library checksums (BITB-493)

`android/gradle/verification-metadata.xml` lists the SHA-256 of every Android library and plugin, and of
the files that describe them (POM and `.module`). Gradle stops any build, on CI or on your machine, when a
file is not on the list or does not match. It does not matter which server the file came from. The
description files are checked because a changed one could add another library, which the refresh would
then list. Never edit the list to make an error go away without finding out why the file is different.

**When you change a library, you do nothing.** The workflow `android-verification.yml` runs on the pull
request:

1. `generate` asks Gradle for everything the builds need and writes the list again. It starts without
   cached libraries, because Gradle can leave a cached description file out of the list.
2. `check` compares each new file with the original repository (Google, Maven Central, the Gradle plugin
   portal or JitPack), never with the mirror. Eight runners share the files.
3. `commit` puts the list on the branch and comments which libraries were added. Old entries stay.

If the build in `generate` fails for another reason (a lint error, code that needs adapting), the list it
got so far is still checked and committed, and `generate` stays red. The comment says that the list may be
incomplete. Fix the build and push: the list is completed then.

Android CI can fail on the commit before that one, because the new library is not listed yet. It runs
again on the new commit. Pull requests from forks get no update.

**A person is needed in two cases** (apart from a failing build).

- **"The Android checksum list was NOT accepted"** (job `check`). A recorded checksum changed, or a
  downloaded file differs from the original. Nothing was committed. Treat it as a possible attack. Read
  the file names in the job summary. Download the file from the original repository and compare its
  `sha256sum` with the list. Do not merge until you know why it differs. JitPack builds files on
  demand, so a rebuild there can raise this alarm without an attack. If you are sure the new file is good,
  change that one checksum by hand in the pull request and say why.
- **"could not be checked, re-run"** (exit code 3). A repository did not answer, often with `429`. Use
  "Re-run failed jobs" later: only the runners that failed start again.

After 3 days the files are gone: use "Re-run all jobs". If two pull requests changed the list and conflict,
merge `main`, keep the list from `main`, and push: the workflow adds what is missing.

A note "published .sha1 is wrong" in a `check` summary needs nothing from you: the file itself matched.

The commit needs the secret `AUTO_UPDATE_PR_TOKEN` (or `RELEASE_PLEASE_TOKEN`), so that CI runs on the
new commit. Dependabot does not update Android libraries today. If that changes, add the token as a
Dependabot secret too, because its pull requests see no others. Without a token, run
the workflow by hand ("Run workflow") and choose the branch.

**To refresh by hand** (JDK 17, from the repository root; a release signing key must be set, any throwaway
key works, see the `generate` job):

```bash
cd android
./gradlew --write-verification-metadata sha256 --no-configuration-cache \
  help assembleDebug assembleDebugAndroidTest testDebugUnitTest lintDebug bundleRelease
cd ..
python3 scripts/android_verification.py add-platforms --file android/gradle/verification-metadata.xml
git diff android/gradle/verification-metadata.xml
```

The files of the instrumented test runner are only complete when the workflow makes the list.
Do this with an empty `GRADLE_USER_HOME` (for example `export GRADLE_USER_HOME=$(mktemp -d)`), or
description files that are already cached can be missing.

A list refreshed by hand is not compared with the original repositories, and `check` does not look at
entries that are already committed. Prefer the workflow. Look for `also-trust` in the diff: Gradle adds it
silently when a recorded file changed. It must not be committed.

**What is not covered:**

- The Robolectric Android jars. Robolectric downloads them itself, and only tests use them.
- Gradle itself (the distribution the wrapper downloads).
- Whether a library was safe when it was first recorded.
- Source and javadoc jars, which Android Studio downloads. They are trusted by name.

### Scripts tests catch-all (BITB-274)

`scripts-tests.yml` runs `make test-scripts` on every PR/push that touches `scripts/**`, the
`Makefile`, `.github/workflows/**`, `.github/actions/**` or some iOS files. The target globs
`scripts/test_*.py`, so a new test file runs with no CI edit. The dedicated workflows (`opencode-ci`, `parity-ci`, `backlog`, ...) stay as the
fast path for their own areas; the catch-all only guarantees nothing ships unexecuted.

Run it locally with the project venv (the API requirements must be installed, because some
tests import `api/`): `make test-scripts`. `DATABASE_URL` defaults to a placeholder URL; no
database or network is used.

Files that cannot run there are listed in `SCRIPTS_TEST_EXCLUDE` in the `Makefile`, and each needs
a reason here (`scripts/test_scripts_tests_guard.py` fails otherwise):

| Excluded file | Reason |
| ------------- | ------ |
| `scripts/test_openrouter_fallback.py` | Manual live script, not a pytest module: exits without `OPENROUTER_API_KEY` and calls the real OpenRouter API at import time. Run it by hand. |
| `scripts/test_make_targets.py` | Red on `main` until BITB-325 / PR #1302 merges; remove this exclusion then. Still runs via `make test-makefile`. |

### Azure CLI command lint (BITB-374)

`az-lint.yml` checks every `az ...` command in the repo against the real Azure CLI, so a wrong flag
fails the PR instead of failing in production (BITB-372's `az acr show-usage --registry` was the
trigger). `scripts/check_az_commands.py` reads the `run:` scripts of the workflows and composite
actions, `scripts/**/*.sh`, `deployment/**/*.sh`, Terraform `local-exec` `command` strings and heredocs in
`deployment/**/*.tf` (`${...}` read as variables), the `Makefile` recipes and `["az", ...]` argv lists in
`scripts/**/*.py` and `api/**/*.py` (including the list passed to a module-local wrapper such as
`_az([...])` whose body is `["az", *args]`; a call with no literal command path is listed as a notice), then asks `az <command> --help` whether the command and each flag
exists. It needs no Azure login and no secrets. `az` inside `echo`, comments, heredocs and other prose
is ignored, and so is the content of `az acr run --cmd "..."`.

```bash
pip install azure-cli==2.93.0      # the version pinned in az-lint.yml (AZ_CLI_VERSION)
make az-lint                       # lint everything (exit 0 clean, 1 findings, 2 no az binary)
make az-lint ARGS="--list"         # print every extracted invocation, no az needed
make az-lint ARGS="--skip-missing-extensions"   # local run without the extensions installed
python3 scripts/check_az_commands.py .github/workflows/acr-purge.yml   # one file
python3 -m pytest scripts/test_check_az_commands.py -q                  # the linter's own tests
```

The pre-push hook `az-lint` runs the same check when `az` is on your PATH and prints a skip notice
otherwise; CI always runs it.

- **Add an extension.** If a command lives in an Azure CLI extension (with dynamic install off the CLI
  reports it as "misspelled", so the linter names the extension itself), add `name==version` to
  `scripts/az-extensions.txt` (versions: `src/index.json` in `Azure/azure-cli-extensions`) and, for a
  new extension command group, a prefix to `KNOWN_EXTENSION_PREFIXES` in the script. CI runs
  `az extension add` for each line. The CLI version is pinned once, in `az-lint.yml`.
- **Allowlist a finding.** Add `path:pattern  # reason` to `scripts/az-lint-allowlist.txt`: `path` is the
  repo-relative file, `pattern` a substring of the normalised command (`az acr show-usage --registry`).
  A reason is mandatory, and an entry that matches no finding fails the run as stale, so delete the
  entry when the command is fixed. Prefer fixing the command; allowlist only what cannot be fixed in the
  same PR, and file a story.
- **Wrapper functions** (`retry az ...`, `xargs az ...`, `bash -c "az ..."`) are not in command position
  and are not linted: call `az` directly where you can.

### Cleaning up stale git worktrees (BITB-377)

Agent sessions leave a full checkout behind per task (`.claude/worktrees`, `$WORKSPACE_DIR/worktrees`).
`scripts/clean_worktrees.py` classifies every linked worktree and removes only the ones where nothing
can be lost. It needs only `git`; install and authenticate `gh` (`gh auth login`) for the PR check,
without it merged-PR worktrees are reported as `REVIEW` instead of `REMOVE`.

```bash
make clean-worktrees                                        # dry run: table + verdict per worktree
make clean-worktrees ARGS="--under .claude/worktrees"       # only worktrees below one directory
make clean-worktrees ARGS="--apply"                         # remove REMOVE, prune PRUNE (asks first)
make clean-worktrees ARGS="--apply --review"                # ...then ask y/N/q for each REVIEW worktree
make clean-worktrees ARGS="--apply --include-keep"            # ...and for each KEEP worktree too (guarded, see below)
make clean-worktrees ARGS="--apply --yes --delete-branches" # unattended, also drop the local branches
python3 -m pytest scripts/test_clean_worktrees.py -q        # the tool's own tests (real temp git repos)
```

| Verdict | Meaning | `--apply` |
| ------- | ------- | --------- |
| `KEEP` | main/current checkout, locked, uncommitted or untracked files, rebase/merge in progress, commits on no remote, open PR | never touched unless `--apply --include-keep` (typed branch name when work would be lost; main/current/locked never offered) |
| `REMOVE` | HEAD is already in `origin/main`, or its PR is merged **and** the PR's head commit is exactly this HEAD | `git worktree remove` (no `--force`) |
| `PRUNE` | the directory is already gone, only git's entry is left | `git worktree prune` |
| `REVIEW` | clean and pushed, but not provably finished: no PR, PR closed unmerged, merged PR with later commits, `gh` unavailable | left alone unless `--apply --review` (asks for each one); `--include-closed` opts the closed-PR case into `REMOVE` |

`--apply --review` walks the `REVIEW` worktrees one at a time, showing the branch, the reason and the newest
commits beyond `origin/main`, and asks `[y/N/q]` for each (`q` stops). It always needs a terminal, and
`--yes` does not skip these prompts: every removal of a `REVIEW` worktree is an explicit `y`. Only the
local checkout goes; the pushed branch stays on the remote, and `--delete-branches` uses the safe
`git branch -d` for them.

`--apply --include-keep` does the same for `KEEP` worktrees (uncommitted files, commits on no remote, open
PR, rebase in progress), because you sometimes do want to throw such a checkout away. Each one first
prints what would be lost: the uncommitted/untracked paths that die with the directory, the commits that
exist on no remote, any operation in progress. Where files or an operation would be lost, a plain `y` is
not accepted: you must type the branch name (the directory name for a detached HEAD) and only then
`git worktree remove --force` runs. A clean worktree with only unpushed commits or an open PR takes `y`,
and its commits stay on the local branch (`--delete-branches` uses `-d`, which refuses an unmerged
branch). The main checkout, the directory you are in and locked worktrees (`git worktree unlock` first)
are never offered. Ctrl-C or a closed stdin stops the walk without removing anything.

The PR check is what makes squash-merged branches (this repo's merge style) removable: the squashed
commit on `main` is not an ancestor of the branch, so `git branch --merged` would call them unmerged.
Matching the PR's head commit to the worktree's HEAD keeps a branch name that was reused after a
merge, with new commits, out of `REMOVE`. The tool fetches first (`git fetch origin --prune`) and
aborts if that fails, because stale remote refs can make unpushed work look pushed; `--no-fetch`
overrides. Remote branches are never deleted, and `--delete-branches` uses `git branch -D` only for
work that is provably in the base branch or a merged PR, otherwise `-d`.

### Python version (BITB-304)

The backend's Python minor version lives in one place, `.python-version` (currently `3.14`).
`api/Dockerfile` must use the same `FROM python:X.Y-slim` tag (enforced by
`api/tests/test_runtime_alignment.py`), every workflow reads it with
`python-version-file: ".python-version"`, and the Black/Ruff/MyPy targets in `api/pyproject.toml`
match it. To bump Python, change `.python-version`, the Dockerfile and the `pyproject.toml`
targets together.

### Story-ID duplicate-claim check (BITB-235)

`story-id-check.yml` fails a PR that adds a `docs/BACKLOG_STORIES/BITB-NNN-*.md`
file whose number is already claimed on the base branch or added by another open
PR against the same base. Deleting the old story file in the same PR releases its
claim (renumbers are fine); adding two files with one number in a single PR is not.
When it fails, renumber this PR's story per `AGENTS.md` -> *Backlog Hygiene*: the
first claimant keeps the ID, the later PR renumbers before merging.

### Branch-protection and skipped checks

When a workflow is skipped because no path matched, GitHub records its status
as **skipped**, not **success**. If your branch-protection rule requires a
specific check (e.g. `Backend API Tests`) to pass, a doc-only PR will be
blocked forever because that check never transitions to success.

**Fix options (choose one):**

1. **Recommended — require a status that always runs.** Change the required
   check from `Backend API Tests` to `Pre-Commit Hooks` (which runs on every
   PR). Backend/frontend test jobs remain as advisory signals on doc-only PRs.

2. **Aggregator job.** Add a tiny `ci-gate` job at the end of
   `test_update.yml` that runs with `if: always()` and checks
   `needs.*.result`. Map `skipped` → success and `failure` → failure. Require
   only `ci-gate` in branch protection.

Re-requesting a review on a doc-only PR will **not** unblock it — the skipped
check simply doesn't meet a "required: success" rule. The approaches above are
the only reliable solutions.

### Stale branches can silently overwrite merged work

If a long-lived branch is created from `main` **before** another PR merges, and
both touch the same file, the older branch can silently revert the newer change
on merge — no conflict, because one branch wholesale-replaces the file the other
edited. This is how the emphasized beta-tester CTA was lost: a homepage refactor
(`page.tsx` → `ChatIsland.tsx`) branched before the CTA landed and carried the
pre-CTA markup.

**Prevent it (recommended):** enable **Settings → Branches → Branch protection
→ "Require branches to be up to date before merging"** on `main`. GitHub then
forces each PR to merge/rebase the latest `main` before it can merge, turning a
silent overwrite into a visible conflict (or at least re-running CI against the
combined tree).

**Defense in depth:** add a focused regression test for any user-facing element
that must not disappear. The CTA is now guarded by the `Android beta-tester CTA`
tests in `frontend/src/app/[locale]/page.test.tsx`, which assert both entry
points to `/tester` (the header pill and the welcome-screen card) still render —
so a future overwrite fails CI instead of shipping.

## Benchmark before you build on a performance claim

If a story's justification is performance, the claim must carry a
measurement at production scale (≥400,000 rows on `verses`, a real
1536-dimension embedding column, comparable hardware) before a second PR
builds on it. A dev-stack timing, or a reasoned argument about what the
query planner "should" do, is not a measurement.

**Cautionary example:** the August 2026 tsvector work (see the
[2026-08-17 tsvector migration outage
retrospective](RETROSPECTIVES/2026-08-17-tsvector-migration-outage.md))
assumed the main search path recomputed `to_tsvector` per row. That was
false — the query was already served by the expression index
`idx_verses_fts_simple`. Benchmarked afterwards at 403,856 rows, routing
`search_verses_text` through the new side table was 37% slower (0.105ms ->
0.144ms); only the `ts_rank` call sites won. The GIN index built on the
assumption was dropped for having no reader, and a planned Phase 2 was
cancelled outright. One hour of benchmarking after the fact could have been
spent before the migration that caused 45 minutes of downtime.

## Commit message convention

This project uses [Conventional Commits](https://www.conventionalcommits.org/).
Every commit title must match:

```
<type>(<scope>): <subject>
```

Common types: `feat`, `fix`, `chore`, `docs`, `ci`, `test`, `refactor`.

The `commitlint.yml` workflow enforces this on every PR.

## Generated web files (BITB-301)

`frontend/src/generated/localeTranslations.json` (the locale -> default Bible translation the
topic landing pages read) is generated from `api/utils/language.py` and never hand-edited:

```bash
python3 scripts/generate_locale_translations.py          # regenerate
python3 scripts/generate_locale_translations.py --check  # CI guard (standard library only)
```

`--check` runs in `test_update.yml` beside the book-map guard; `api/tests/test_locale_translation_map_parity.py`
proves the committed file equals the live `utils.language` values. The generator's own tests are
`scripts/test_generate_locale_translations.py`.

`frontend/scripts/validate-topics.mjs` checks every reference in `frontend/content/topics.json` against
every translation of a **running** API and writes a Markdown review table (run it before changing the
verse lists; it is not part of CI, see BITB-460):

```bash
cd frontend && node scripts/validate-topics.mjs --api "$NEXT_PUBLIC_API_URL" --out /tmp/topics-review.md
```

## Translation completeness

The Android string-resource translation-validation job (`android-ci.yml`,
`translation-validation` step) requires every key in
`android/app/src/main/res/values/strings.xml` (default English) to also exist
in every locale file under `values-{locale}/strings.xml`.

When you add a new string key to the default file, add a matching key to
**all** locale files in the same PR. The CI job will fail and list every
missing key if you forget.

Supported locales: `ar`, `de`, `es`, `fr`, `hi`, `it`, `ko`, `pt`, `ru`, `zh`.
