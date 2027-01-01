# AGENTS.md - Claude Code Context

## Project Overview

**Vox Quieta** is a multilingual AI-powered Bible study app.
Users chat with an AI about the Bible, and the app detects verse references
in responses, linking them to scripture. Deployed on Azure.

**Tech stack:** Python 3.14 / FastAPI / PostgreSQL 16 + pgvector /
Next.js / React / TypeScript / Kotlin / Jetpack Compose / Terraform / Azure

## Standard Workflow: Plan → Build → Verify

**This is the default operating procedure for any non-trivial task** (a feature,
a bug fix, or a refactor — anything beyond a true one-line/typo change). It runs
as a four-stage relay across models so that specifying, planning and verification are done
by a stronger model and the bulk implementation by a faster one:

0. **Specify — Opus.** Gather *all* the requirements before planning. Do a quick
   code read so the questions are informed, then interview the user with
   `AskUserQuestion` (2–4 options per question, recommended option first) and
   write a short spec into the `BITB-NNN` story file: user story / bug report,
   functional requirements, non-functional requirements (platforms, the 11
   languages, accessibility, performance), acceptance criteria, out of scope, and
   open questions. The user confirms the spec before Plan starts; nothing gets
   built without one.
1. **Plan — Opus.** Explore the codebase first (read the relevant files, find
   existing utilities/patterns to reuse), then write an explicit plan: the
   problem, the precise changes per file, and how it will be verified. Resolve
   ambiguity with the user *before* coding, not after. Also create/update the
   backlog story (see *Backlog Hygiene*) as part of planning.
2. **Build — Sonnet.** Delegate the implementation to a Sonnet subagent
   (`Agent` with `model: sonnet`), handing it the approved plan as its brief.
   It makes all the code, test, migration, and i18n changes on the feature branch.
3. **Verify — Opus.** Spin up a *separate* Opus subagent (`Agent` with
   `model: opus`) to independently run the backend + frontend (+ Android, if
   touched) test suites and review the diff against the plan's acceptance
   criteria. It reports pass/fail with evidence; the main session fixes any gaps
   it finds before commit/PR.

   > **Why the strongest model verifies (not a cheaper one).** Verification is
   > the hardest reasoning step — catching a subtle bug the builder missed is
   > harder than writing the code — so it runs on the strongest reasoner, not
   > a weaker one that would rubber-stamp the very bugs it should catch. The
   > lever that makes it independent is a *fresh subagent with no build context*
   > that actually **runs the tests**, not model diversity. If you want a second,
   > uncorrelated pass, add a **Sonnet 5** verifier alongside (different lineage,
   > fails differently) — but keep Opus in the primary critic seat. **Haiku 4.5**
   > is only for cheap pre-gating (lint / typecheck / a quick smoke run), never
   > the final correctness verifier.
   >
   > **Risk-tier the verification (BITB-286).** A fresh verifier session is
   > **mandatory** for high-risk diffs: application code, security, the
   > opencode plugin/config, infra manifests, anything a green CI run cannot
   > semantically judge. For **low-risk, mechanical changes** — docs-only,
   > generated-config regeneration, mechanical merge reconciliation,
   > backlog/story edits — builder self-verification + green CI + the
   > orchestrator's targeted spot-checks suffice; do not spend a verifier
   > session on changes CI already gates mechanically (2026-11-09: two
   > verifier dispatches returned "cannot verify" static reviews that the
   > orchestrator redid in a handful of cheap commands). When you DO dispatch
   > the verifier, make sure its tool allowlist actually covers the
   > verification work (gh status polls, node test runs, venv python) — a
   > verifier that cannot execute is theater, not verification.

**Loop back until it passes.** The relay is a loop, not a single pass:
Verify FAIL (or red CI on the PR) → hand the findings back to Build as a fix
brief → re-verify with a fresh Opus verifier → repeat until PASS. Escalate to
the user instead of looping when the same finding recurs twice or the fix needs
a decision the plan didn't make.

```text
Specify (Opus) ──► Plan (Opus) ──► Build (Sonnet) ──► Verify (Opus) ──PASS──► commit / PR / CI green ──► done
                                      ▲                    │                        │
                                      └──── FAIL: findings ┘◄──── CI red ───────────┘
```

**Bug reports use the same relay.** When the user reports a bug ("I installed
the app on a tablet and …"), treat requirement gathering as part of Stage 1:
find the root cause in code first, then ask the user only the decisions that
change the outcome (which platform, desired behaviour) via `AskUserQuestion`,
and file the bug as a `BITB-NNN` story *before* delegating the build — never as
a GitHub Issue.

**OpenShell sandbox (BITB-504).** The sandbox image (`k8s/openshell/image`) bakes in Python 3.14, an
offline wheelhouse for `api/requirements-dev.txt` and the dev tools, and the pre-commit hook
environments. Backend unit tests that need no database, `ruff`, `black`, `mypy`, `bandit` and
`pre-commit` run there (`make venv`, then `pip install -r api/requirements-dev.txt`; `pip` is
offline by design). The database, frontend, Android and iOS suites stay in CI. When you change
`api/requirements*.txt` or `.pre-commit-config.yaml`, update the copies in `k8s/openshell/image/`
(`api/tests/test_openshell_image_inputs.py` fails otherwise). The npm plugin in `opencode.json` is baked in
too (BITB-521): change `OPENCODE_PLUGIN` in the image's Dockerfile with it.

**When a suite can't run in the sandbox** (e.g. Android Gradle can't fetch the
AGP plugin behind the agent proxy), both Build and Verify must say so
explicitly. The verifier compensates with a deeper static review, and the PR's
CI run becomes the authoritative test gate: watch it and fix any failure
before calling the task done.

This composes with — it does not replace — the **Testing** rule (every change
ships with tests) and **Backlog Hygiene** (every change has a story). Trivial
one-liners may skip the relay, but still need tests where behaviour changes.

> One-shot entry point: the `/plan-build-verify <task>` slash command
> (`.claude/commands/plan-build-verify.md`) runs this relay end to end.

## Subagent Delegation Reliability (opencode runtime)

- **Subagents never ask questions.** Every `mode: subagent` agent in
  `.opencode/agents/` has the `question` tool denied. A subagent has no
  interactive user: a question can never be answered, and on opencode ≤1.18
  the call parks the session forever while the parent's dispatch blocks with
  it (incident 2026-11-07, BITB-269 — a 9h34m orchestrator hang traced to one
  `message=asking` line in the runtime log). A builder that hits an
  ambiguity proceeds with the best evidence-based option and reports the
  blocker + recommendation in its final task result.
- **Dispatch briefs identify PRs by number + `refs/pull/<n>/head`, never
  hand-copied branch names.** The 2026-11-07 hang was triggered by a brief
  naming the wrong branch (PR 1241's for PR 1248's), sending the child after
  a lint violation that did not exist there until it asked.
- **Builder briefs never poll CI to green (BITB-369).** A brief that tells a
  builder to "poll until green" parks a paid session in sleep loops —
  observed 2026-11-26: 14 bounded status reads over ~7 idle minutes on the
  netpol PR. The contract: ONE status read after push to confirm CI
  started, then return. CI watching is the orchestrator's job (single
  bounded reads) or, if delegated at all, a free-tier lane's
  (i18n-qa / verse-parity-keeper). A red check found at that single read
  goes back to the builder as a fix brief with the job name and a
  ≤20-line excerpt.
- **Dispatch briefs never carry raw host addresses (BITB-369).** The
  redaction middleware that masks addresses in agent tool output also
  rejects tool calls whose arguments carry address-shaped literals: a
  brief containing a bare endpoint URL or an address-shaped regex dies
  with "Request blocked by content filter", on dispatch AND on resume
  (the poisoned brief text stays in the child's context). Real addresses
  move ONLY by shell expansion from an on-disk file (jq/cut out of the
  committed manifest or the workspace config) into a placeholder in
  authored files — never as literal text in a brief, tool argument,
  commit message, PR body, or prose. Observed both ways 2026-11-26: the
  literal-carrying brief was blocked twice; the placeholder-plus-extraction
  briefs shipped three PRs.
- **A content-filter dispatch failure ≠ no work done — audit the worktree
  before re-dispatching.** Observed 2026-11-21 (BITB-322): two `fullstack-engineer`
  dispatches died with `Request blocked by content filter: Content filter
  redaction would produce invalid tool call arguments` — on every fallback
  model — yet each had already written most of the implementation uncommitted
  in the worktree. The filter strikes mid-session (on requests echoing
  safety-domain fixture text), not on the brief alone, so the parent's terminal
  error does not mean "nothing happened". The recovery brief must (a) strip
  safety-domain vocabulary and stay purely mechanical — story files carry the
  semantics, and file reads pass the filter where brief prose does not — and
  (b) instruct the child to AUDIT any uncommitted work from prior attempts and
  salvage the sound parts instead of rebuilding. The recovering dispatch
  salvaged ~90% of a "failed" dispatch's work this way (BITB-357).
- **A run is not complete while a dispatched token lacks a terminal outcome**
  (result delivered / recovered via `task_id` / confirmed dead). See the
  orchestrator agent definition (`.opencode/agents/orchestrator.md`) for the
  `Task cancelled` recovery checklist and the resume-after-idle ritual.
- **The task-reliability plugin watches for stuck children (BITB-269).**
  OpenCode loads it from the checkout's `.opencode/plugin/`; `opencode.json`
  does not list it (the absolute path the KubeOpenCode pod needed was removed,
  BITB-491). On top of the BITB-169 registry it
  records `question.asked` bus events for subagent sessions as
  `status: "asking"` lines and, when a tracked child shows no activity for
  `TASK_RELIABILITY_STUCK_SECONDS` (default 1200s), appends one
  `status: "stuck"` line per stall and aborts the session best-effort via
  the plugin `client` (`client.session.abort`) — the same un-wedge a human
  prompt performed 9.5 hours into the 2026-11-07 incident. It also watches
  for silently-stalled LLM streams (BITB-270, the "Class B" hang): a
  tracked child whose stream produces no part delta/update beyond
  `STREAM_IDLE_SECONDS` (default 180s) — with a tool call in flight
  explicitly guarded, so a long bash run is never flagged — gets one
  `status: "stalled-stream"` line plus the same best-effort abort. On
  opencode 1.18.31 the abort itself cannot kill a mid-generation message
  (`session.abort` returns a server error), so the registry line is the
  deliverable: read it, abort/re-dispatch per the recovery ritual. The
  stream-idle watchdog is the fast path for frozen streams; the 1200s
  stuck watchdog remains the catch-all for hung tools. Everything stays
  inert-by-design: hooks are try/catch-wrapped and never break a tool call
  or startup.
- **Keep the plugin module to its `default` export, alone in
  `.opencode/plugin/`.** OpenCode 1.18.31 failed the whole load over a string
  constant beside a function default (`Plugin export is not a function`, the
  2026-11-08 live failure). Since BITB-472 the default is an object: `server()`
  is the OpenCode 1 entry, `setup()` the OpenCode 2 one. OpenCode 2 loads every
  file in `.opencode/plugin/`, so helpers, the V2 adapter and tests live in
  `.opencode/lib/`. `make test-opencode-plugin` (and `opencode-ci.yml`) run the
  suites that enforce this — keep them green when touching the plugin. `make
  sync-opencode-configmap` fast-forwards the pod's shared checkout to
  `origin/main` and runs them in the pod before syncing the config (merge the
  PR first, then sync).
- **On OpenCode 2 (BITB-472)** the registry defaults to
  `~/.local/state/opencode/task-registry.jsonl` (`XDG_STATE_HOME` is honoured;
  `TASK_RELIABILITY_REGISTRY` overrides), the watched tool is `subagent`, and
  there is no cancelled-result hint. Details in the BITB-472 story.

## Repository Layout

```text
api/                  Python backend (FastAPI)
  chat/               Chat service, prompts, topic extraction
  providers/          LLM & embedding provider abstraction
  scripture/          Bible database models, repository, semantic search
  routes/             API route handlers
  middleware/         CORS, rate limiting, access audit
  tests/              pytest test suite
  config.py           Pydantic Settings (all env vars)
  main.py             FastAPI app entrypoint

frontend/             Next.js web app
  src/app/            App router pages (Next.js)
  src/components/     React components
  src/lib/            Verse parsing, API client, utilities
  src/i18n/           next-intl routing config
  src/test/           Vitest test suite
  messages/           i18n translation JSON files (11 languages)

android/              Native Android app (Kotlin / Jetpack Compose)
  app/src/main/       Main source set
  app/src/test/       JVM unit tests

ios/                  Native iOS app (Swift / SwiftUI, iPhone and iPad), BITB-087, BITB-428
  VoxQuietaCore/      Foundation-only Swift package: models, SSE parser, Turnstile
                        state machine, citation-span renderer (slice 1)
  project.yml         XcodeGen spec (VoxQuieta.xcodeproj is generated, never committed)
  Config/             xcconfig placeholders for API base address / Turnstile site key (empty)
  App/VoxQuieta/      App shell (slice 2): chat, history, settings, Turnstile WKWebView host
  App/VoxQuietaTests/ XCTest unit tests for the app target
  Localization/       ios_translations.json: authored iOS-only translations; Localizable.xcstrings is
                        generated by scripts/generate_ios_strings.py (never hand-edited)
  App/VoxQuieta/Assets.xcassets, PrivacyInfo.xcprivacy  App Store Connect prerequisites (slice 4)

k8s/                  Home-cluster KubeOpenCode deployment — THE canonical
  kubeopencode/       home for ALL kubeopencode manifests + docs (BITB-285):
                        Agent CRs (agent-default-wf2.yaml, agent-default-wf3.yaml,
                        suspended agent-desktop.yaml), the agents.md model table,
                        NetworkPolicies, least-privilege RBAC, mobile access,
                        dev-image/, custom-opencode-image.md. deployment/kubeopencode/
                        is an obsolete stub — never add content there.
                        The opencode config-sync runbook + pre-merge live-config
                        gate live in k8s/kubeopencode/README.md.

deployment/           Terraform configs for Azure — ONLY Terraform (the old
                        kubeopencode/ subfolder is an obsolete stub, BITB-285)
scripts/              DB init, embedding generation, migrations, env validation
                        scripts/backlog.py = offline story queries (`make backlog`, BITB-313)
data/                 Bible data files
docs/                 Project documentation
```

## Development Setup

Docker run modes (full matrix in `docs/LOCAL_DEVELOPMENT.md`):

```bash
make docker-up               # fully local stack (Ollama + local Postgres), auto-creates .env.local
make docker-up-dev           # second stack on shifted ports (3001/8001), auto-creates .env.dev
make docker-up-local-prod    # local containers -> PROD DB + cloud LLMs (needs .env.production)
```

### Backend

```bash
make setup-dev            # Creates venv, installs deps, sets up pre-commit hooks
source .venv/bin/activate
cd api && uvicorn main:app --reload
```

### Frontend

```bash
cd frontend && npm install && npm run dev
```

### Android

Requires JDK 17. Open `android/` in Android Studio or use Gradle CLI.

### Environment Variables

Source of truth: `scripts/env-manifest.yaml`

Critical variables:

- `DATABASE_URL` - PostgreSQL connection string (required for backend and tests)
- `LLM_PROVIDER` - `claude` | `ollama` | `openrouter`
- `ANTHROPIC_API_KEY` - Required when LLM_PROVIDER=claude
- `OPENROUTER_API_KEY` - Required when LLM_PROVIDER=openrouter
- `EMBEDDING_PROVIDER` - `azure_openai` | `ollama`
- `EMBEDDING_DIMENSIONS` - Vector dimensions (default `1024`, Ollama mxbai-embed-large's size;
  set to `1536` with `EMBEDDING_PROVIDER=azure_openai` + `text-embedding-3-small`/`ada-002`.
  Enforced at Settings() startup for both providers, BITB-107)
- `NEXT_PUBLIC_API_URL` - Backend URL for frontend

## Testing

> **Rule: every code change must ship with tests. No exceptions.**
>
> - Bug fix → add a regression test that would have caught the bug
> - New feature → add tests covering the happy path and key edge cases
> - Refactor → ensure existing tests still pass; add tests for any newly
>   reachable behaviour
>
> Do not open or update a PR without tests. CI running green is necessary
> but not sufficient — reviewers will reject PRs that lack coverage for
> the changed code.

### Multilingual & Multi-Version Correctness (required)

> **Rule: any change touching verse parsing, scripture grounding,
> citation/reference handling, search/retrieval, prompts, or anything else
> that is translation-dependent MUST be planned, implemented, verified, and
> tested across ALL 11 supported languages AND representative bible versions.**
>
> - Ship a **parametrized cross-language test** (en, it, de, es, fr, pt, ar, ru,
>   zh, hi, ko) — not an English-only happy path. English-shaped coverage that
>   silently breaks CJK/RTL/Devanagari is exactly how regressions ship.
> - Cover the variants that actually occur in the wild: **parenthesized/bracketed
>   citations** `(John 3:16)` / `[Salmo 23:1]`, **CJK/fullwidth punctuation**
>   `（…）` `「…」` `：` `，`, **RTL Arabic**, **Devanagari**, **German comma
>   separators** `Johannes 3,16`, **numbered books**, and **ranges**.
> - Prove **version-faithfulness**: the result must use the *user's selected
>   translation's* text, never a hardcoded one (test e.g. KJV vs WEB).
> - Verse detection lives in **three parsers that must stay in sync** (backend,
>   frontend, Android — see *Verse Detection / Parsing*). Mirror the change and
>   add a parity test in each. They diverge subtly — don't assume parity, assert
>   it. (This note used to say the backend supported German comma separators but
>   the frontend didn't; all three parsers now accept `[:,：]` (colon, comma, fullwidth colon),
>   the range separators `[-–～〜]` and fullwidth digits `０-９` (BITB-179) — the
>   separators/digits live in `tests/fixtures/verse_grammar.json`, verified directly against
>   `frontend/src/lib/versePatterns.ts` and the Android `ChatMessageItem.kt`
>   regex on 2026-09-27, extended 2026-10-11. This note is deliberately kept as a worked example of a
>   real historical divergence, not a live one — re-verify before citing it.)

### Backend Tests

```bash
# Unit tests (no DB needed for most tests)
cd api && python -m pytest tests/ -x -q

# With a real DB (needed for integration/DB tests)
DATABASE_URL=postgresql://user:pass@localhost/dbname python -m pytest tests/ -x -q  # pragma: allowlist secret

# Migration tests
cd scripts/migrations && DATABASE_URL=postgresql://test:test@localhost/test python -m pytest test_run_migrations.py -v  # pragma: allowlist secret
```

Pytest markers: `network`, `golden_set`, `functional`, `e2e`

### Frontend Tests

```bash
cd frontend && npx vitest run          # Unit tests
cd frontend && npm run lint            # ESLint
cd frontend && npx tsc --noEmit        # Type check
cd frontend && npm run build           # Build check
```

### Android Tests

```bash
cd android && ./gradlew testDebugUnitTest --no-daemon
cd android && ./gradlew :app:testDebugUnitTest -PcomposeTestsOnly --tests "*ComposeTest" --no-daemon   # Robolectric Compose UI tests (BITB-034)
cd android && ./gradlew lint
```

Compose UI tests follow the `*ComposeTest.kt` filename convention and run as `testDebugUnitTest` with
`-PcomposeTestsOnly` (there is no separate Gradle task). They are excluded from the standard
`testDebugUnitTest` job.
See `android/COMPOSE_TESTS.md` for the full tier description and rollout plan.

### All at once

```bash
make test                  # Backend + frontend
make test-scripts          # Every scripts/test_*.py (catch-all, BITB-274; exclusions in docs/CONTRIBUTING.md)
make android-test          # Android JVM unit tests
make android-test-compose  # Android Compose UI tests (Robolectric — separate tier)
make ios-test              # iOS no-verse-regex guard + VoxQuietaCore Swift tests (needs a Swift toolchain)
make ios-app-test          # xcodegen generate + xcodebuild test on a simulator (macOS, Xcode 16+)
```

### iOS Tests

```bash
make ios-test                                   # guard + self-test + swift test
cd ios/VoxQuietaCore && swift test              # Swift package tests only
bash scripts/check_ios_no_verse_regex.sh        # regex guard only (no Swift needed)
```

CI: `.github/workflows/ios-ci.yml` (macOS runner). See `ios/README.md`.

### opencode config changes (BITB-280)

Any change to `opencode.json`, `.opencode/**`, or
`scripts/generate-opencode-config.py` must pass the **live-config gate**
before pushing: `make test-opencode-config-live` (boots a scratch server of the
opencode version in `k8s/openshell/image/Dockerfile` on this checkout, with an
isolated HOME/XDG; every plugin and agent must load and no config value may be
skipped) and `make test-opencode-config-live-selftest` (injects known defects and
requires the gate to catch them). CI runs both on every config-path change and
when the sandbox's opencode version changes (BITB-567).
See `k8s/kubeopencode/README.md` → *Pre-merge checklist for opencode
config changes*.

## Code Style & Linting

### Python (api/)

- **Black** - formatter, line length 100, target Python 3.14
- **Ruff** - linter (replaces flake8/isort), rules: E,F,W,C90,I,N (E501 ignored)
- **MyPy** - type checker, `ignore_missing_imports=true`
- **Bandit** - security linter (skips B101, B601, B608)

### Frontend (frontend/)

- **ESLint 9** - flat config (`eslint.config.mjs`)
- **Prettier** - formatting
- **TypeScript** - strict mode via `tsconfig.json`

### Pre-commit Hooks

Configured in `.pre-commit-config.yaml`. Install with `make install-hooks`
(installs the `pre-commit`, `commit-msg` and `pre-push` hook types).

Hooks are split into stages (BITB-243):

- **Commit stage (fast):** trailing-whitespace, end-of-file-fixer,
  check-yaml/json, check-added-large-files, check-merge-conflict,
  check-case-conflict, mixed-line-ending, detect-private-key, Black, Ruff.
- **Pre-push stage (slow — they also run in CI on every PR):** MyPy, Bandit,
  hadolint (Dockerfiles), Prettier (YAML + frontend), yamllint, detect-secrets,
  shellcheck, markdownlint, ESLint.

`make pre-commit` (`pre-commit run --all-files`) still runs every hook
regardless of stage.

Format commands: `make format` (auto-fix Python + frontend)

## CI/CD Pipeline

### On Pull Request (`test_update.yml`)

| Job | What it does |
| ----- | ------------- |
| `backend-tests` | Ruff, Black, MyPy, pytest (PostgreSQL 16 + pgvector service) |
| `frontend-tests` | npm lint, tsc, vitest, build (Node 22.x + 26.x matrix) |
| `integration-tests` | Docker Compose: health check, scripture search, chat, streaming, frontend |
| `security-check` | Python + npm dependency vulnerability scans |

### Azure CLI lint (`az-lint.yml`, BITB-374)

`az` commands are linted against the real Azure CLI (`make az-lint`, `az-lint.yml`, BITB-374): check
every new az command with it before proposing it. Path-filtered; no Azure login or secrets.

### Android CI (`android-ci.yml`)

| Job | What it does |
| ----- | ------------- |
| `translation-validation` | Ensures all strings exist in all locale files |
| `unit-tests` | JVM testDebugUnitTest |
| `lint` | Kotlin lint with baseline |
| `compile-check` | compileDebugKotlin + compileReleaseKotlin |
| `instrumented-tests` | Android emulator (API 29) |
| `secrets-scan` | TruffleHog + detect-secrets |
| `dependency-check` | OWASP Dependency-Check (CVE threshold 7.0) |
| `apk-security-check` | Manifest security flags |
| `build` | Production APK (gated by security checks) |

Gradle jobs cache through `.github/actions/android-gradle-cache`, never `cache: gradle` (BITB-492,
`docs/CONTRIBUTING.md` → *Android Gradle cache*).
Every library must match `android/gradle/verification-metadata.xml`; `android-verification.yml` refreshes it
on a pull request (BITB-493, `docs/CONTRIBUTING.md` → *Android library checksums*). Never edit it by hand to
silence an error.

### Android Compose UI Tests (`android-compose-tests.yml`)

Independent workflow — **not a required check** while the tier stabilises.

| Job | What it does |
| ----- | ------------- |
| `compose-ui-tests` | Robolectric `testDebugUnitTest -PcomposeTestsOnly` — `*ComposeTest.kt` classes only |

Artifacts uploaded on every run: HTML report + JUnit XML (14-day retention).
See `android/COMPOSE_TESTS.md` for the tier design and promotion checklist.

### iOS CI (`ios-ci.yml`)

| Job | What it does |
| ----- | ------------- |
| `no-verse-regex` | `scripts/check_ios_no_verse_regex.sh` self-test + scan (Ubuntu) |
| `openapi-contract` | `scripts/test_ios_parity_contract.py`: iOS feedback and crisis-resources request bodies vs `docs/parity/openapi.json` (Ubuntu, BITB-429 P2) |
| `string-catalog` | `scripts/generate_ios_strings.py --check` (catalog current, 11 languages, placeholders) + its pytest (Ubuntu, BITB-429) |
| `theme-parity` | `scripts/test_ios_theme_parity.py`: iOS palette hex values vs Android `Theme.kt`, light and dark (Ubuntu, BITB-437) |
| `core-tests` | macOS: `swift build` + `swift test` in `ios/VoxQuietaCore`, plus the guard |
| `whats-new` | `scripts/test_generate_ios_whats_new.py`: the newest `release-notes/<version>/` has all 11 languages and the generator output is well formed (Ubuntu, BITB-444) |
| `app-tests` | macOS: `scripts/generate_ios_whats_new.py` (bundles the newest release notes), `xcodegen generate`, `xcodebuild build-for-testing` + `test-without-building` for `VoxQuieta` on an iPhone and an iPad simulator (one build, two test runs; unsigned, empty config placeholders) |

Path-filtered to `ios/**`, the string and What's New generators, `release-notes/**`, `.release-please-manifest.json` and Android `values*/strings.xml`. The guard also scans `ios/App/VoxQuieta`. XCUITest arrives with a later
BITB-087 slice.

`ios-testflight.yml` (slice 4; `workflow_dispatch` with input `dry_run`, and since BITB-436 an automatic upload on every push to `main` that changes the app, skippable with `[skip testflight]` in the commit message, and also started by changes to `release-notes/**` or the release manifest; it runs `scripts/generate_ios_whats_new.py` before `xcodegen generate`): cloud-signed
`xcodebuild archive` + `-exportArchive` upload to TestFlight via `scripts/ios_testflight.py`;
secrets and variables listed in `ios/README.md`. Optional input `xcode_version`; helper subcommands
`check-env`, `check-device-family`, `write-xcconfig`, `write-key`, `export-options`, `build-number`,
`destination`, `pick-xcode`, `scrub-logs`, and since BITB-088 `check-tag`, `marketing-version`, `ci-verdict`. A `vX.Y.Z`
tag also runs it: a `gate` job checks the tag against `.release-please-manifest.json` and iOS CI before the upload,
the build number is the Unix time when the macOS job starts, and the app version is the manifest's
(`docs/RELEASE_PROCESS.md` -> *iOS publish chain*). It never submits for App Review. Unproven until its first real dispatch or tag.

### Auto-update PR branches (`auto-update-prs.yml`)

When `main` moves, updates opted-in open PRs (auto-merge enabled or `autoupdate` label)
that are behind it, so auto-merge can proceed. Skips drafts, forks, Dependabot and
release-please PRs. Needs secret `AUTO_UPDATE_PR_TOKEN` (falls back to
`RELEASE_PLEASE_TOKEN`) because `GITHUB_TOKEN` updates do not trigger CI. See the BITB-165 story.

### Scheduled model and dependency checks (BITB-304)

| Workflow | Schedule | What it does |
| ----- | ----- | ------------- |
| `model-existence-probe.yml` | Weekly (Mon 06:17 UTC) | `scripts/check_configured_models.py`: fails if any configured OpenRouter/Claude model ID has been retired (exit 1), exit 2 on a network error |
| `dependency-majors-report.yml` | Quarterly | `scripts/report_dependency_majors.py`: job-summary table of direct deps behind a major (report only) |

Details: `docs/CONTRIBUTING.md` → *Scheduled workflows*.

### Deployment (`azure-deploy.yml`)

Deploys to Azure on push to `main`.

## Git Conventions

- **Commit format:** `type(scope): description` (imperative mood, lowercase)
- **Types:** `feat`, `fix`, `docs`, `chore`, `ci`, `refactor`, `test`, `merge`
- **Scope:** optional, e.g. `api`, `android`, `frontend`, `deps`
- **Examples:**
  - `feat(api): add access audit middleware (#388)`
  - `fix: add 27 Chinese book name aliases`
  - `docs: add BITB-025 backlog item`
- **Branch naming:** `feature/description`, `fix/description`, or `claude/description`

### Choosing the right type: `feat` vs `chore`, and the story's `kind`

Two labels describe every change, and they answer different questions:

- **The story's `kind`** (front matter, BITB-368): what the change means for the product —
  `feature`, `nfr`, `fix`, `chore` or `spike`. It decides whether the change appears in the
  product release notes. Definitions and examples: `docs/backlog/LEGEND.md`.
- **The commit type** (PR title): how the change lands — it drives the semver bump and the
  CHANGELOG section.

They must agree. `.github/workflows/pr-kind.yml` (BITB-366) fails a PR whose type does not fit
its stories' kind, and labels every PR `kind/<kind>`:

| Story `kind` | Allowed PR types | Example |
|--------------|------------------|---------|
| `feature` | `feat:` | `feat(android): enable follow-up chips (BITB-278)` |
| `nfr` | `feat:`, `fix:`, `perf:` | `fix(api): rate-limit search and church endpoints (BITB-298)` |
| `fix` | `fix:` | `fix(web,android): start a new chat when the language changes (BITB-331)` |
| `chore` | `chore:`, `ci:`, `build:`, `docs:`, `test:`, `refactor:`, `style:` | `ci(opencode): pre-merge live-config gate (BITB-280)` |
| `spike` | `chore:`, `docs:` | `docs: decision record for intent routing (BITB-259)` |

**Agent, opencode/kubeopencode, CI and test tooling is `chore`, never `fix:`/`feat:`**, even
when it fixes a real bug in the tooling: `fix:` puts it in the release notes users read (v1.60.0
listed five opencode fixes). Conversely, a change a user can see or feel is never `chore:` —
`chore:` is hidden in the changelog (`"hidden": true` in `release-please-config.json`).

### Conventional Commits enforcement

**Conventional Commits are enforced on every PR** via
`.github/workflows/commitlint.yml` (`wagoid/commitlint-github-action`). PRs
whose commit messages do not follow the `type(scope): description` format will
fail CI. See `commitlint.config.cjs` for the full allowed type list.

**The PR title itself must also be a conventional commit.** This repo uses
squash-merge, so the PR title becomes the commit subject on `main`.
`release-please` scans only top-level commit subjects — a non-conventional
PR title produces an unrecognised commit and the change is silently dropped
from the next release's changelog (this happened on #565 → v1.6.2). The
`Lint PR Title` job in `commitlint.yml` blocks merging until the title is a
valid conventional commit; rename the PR if it fails.

### Automated release tagging (release-please)

**Do NOT create `vX.Y.Z` git tags manually.** Semver tags are created
automatically by [release-please](https://github.com/googleapis/release-please)
whenever a "Release PR" is merged into `main`. The tag triggers
`android-publish.yml` which uploads the AAB to the Google Play internal track.

See `docs/RELEASE_PROCESS.md` for the full release flow, the required
`RELEASE_PLEASE_TOKEN` PAT secret, and instructions for promoting builds to
beta/production.

### Git Worktree Pattern

When making code changes (especially for Android or any task that should not
disturb the main working directory), always use `git worktree` in a location
that is **not** ephemeral storage:

```bash
# Worktrees go on persistent storage. On KubeOpenCode the agent sets
# WORKSPACE_DIR (a PVC-backed volume, BITB-128); elsewhere /tmp is fine.
WORKTREE_ROOT="${WORKSPACE_DIR:-/tmp}/worktrees"
mkdir -p "$WORKTREE_ROOT"

# Create a new worktree from the latest remote main
git fetch origin
git worktree add "$WORKTREE_ROOT/<short-name>" -b <branch-name> origin/main

# Or check out an existing branch
git worktree add "$WORKTREE_ROOT/<short-name>" origin/<branch-name>

# Work inside the worktree
cd "$WORKTREE_ROOT/<short-name>"
# … make changes, commit, push …

# Clean up when done
git worktree remove "$WORKTREE_ROOT/<short-name>"
```

**Why not the main working directory?** It is shared and should not be modified
directly by automated agents.

**Why not `/tmp` on KubeOpenCode?** `spec.persistence.workspace` (BITB-128)
persists `spec.workspaceDir` only — **`/tmp` is not persisted**. A pod restart
(routine: the README requires `kubectl delete pod` after every
`make sync-opencode-configmap`) destroys a `/tmp` worktree and every unpushed
commit in it, silently. On a developer machine `/tmp` survives until reboot and
remains an acceptable default, which is why `WORKSPACE_DIR` is only a fallback
above.

**`worktrees/` is gitignored.** On KubeOpenCode the repo is checked out *at*
`$WORKSPACE_DIR`, so `$WORKSPACE_DIR/worktrees` sits inside the working tree.
The `.gitignore` entry keeps it out of `git status` and, critically, out of
`git clean -fdx`.

**Always clean up** worktrees with `git worktree remove` after pushing, to
avoid stale entries accumulating in `.git/worktrees/`.
When worktrees have piled up anyway, `make clean-worktrees` (BITB-377) lists each one with a
safe-to-delete verdict, including the PR check this squash-merge repo needs; see
`docs/CONTRIBUTING.md` -> *Cleaning up stale git worktrees*.

### Backlog Hygiene

**The backlog is always kept in sync — no exceptions.**

- **Stories live in the repo, not in GitHub Issues.** This project does
  **not** use GitHub Issues for backlog/story tracking. Never create a
  GitHub Issue to capture a story, requirement, or follow-up — record it in
  the backlog files described below instead.
- **Story files are the single source of truth (BITB-313).** Every story file in
  `docs/BACKLOG_STORIES/` (and the older ones in `docs/DONE/`) starts with a YAML front-matter
  block: `id`, `status` (`todo | in-progress | in-review | blocked | done | cancelled`),
  `priority` (`P0..P3 | icebox`), `kind` (`feature | nfr | fix | chore | spike`), optional
  `milestone` (`R1`, `R2`, ...), `size` (`XS..XL`), optional `rank`, `created`, `prs`,
  `follow_ups`, `depends_on`, `supersedes` — one key per line, fixed order, schema in
  `docs/backlog/LEGEND.md`. **Every new story gets a `kind`** (BITB-368): it decides whether
  the change reaches the product release notes, independently of the commit type. The title is the single `# BITB-NNN: Title` heading.
  `docs/BACKLOG.md` is a ~50-line stub that **feature PRs never edit** (the `backlog-stub-guard`
  CI job fails any PR that touches it); there is no hand-written index and no hand-written changelog.
- **Find stories with `make backlog`, never by reading a big file.** `make backlog ARGS="list"`
  (open stories, one line each, ≤ 12 KB), `ARGS="list --priority P0,P1 --grep chat"`,
  `ARGS="show BITB-NNN"` (path + front matter; add `--full`), `make backlog-changelog`,
  `make backlog-check` (validates all front matter; also run by `make test` and CI). Then open
  only the one story file you need. Edit a status with a single-line change, e.g.
  `status: todo` → `status: in-progress`. Offline, stdlib-only: `python3 scripts/backlog.py --help`.
- **Migration notes** (`**Migration note (2026-11-13, …):**`) are frozen 2026-11-13 context, not live state. When you change `status`/`priority`, update or delete the note.
- **When creating a new story:** create **one file**,
  `docs/BACKLOG_STORIES/BITB-<NNN>-<slug>.md`, with the front matter above (start from any recent
  story). Nothing else to update. Open the PR immediately (it is the id claim, see below).
- **When completing a story:** edit its front matter only: `status: done` and `prs: [N]`. The
  file stays where it is; no index entry to update, no file to move.
- **The PR that completes a story sets `status: done` in that same PR** (BITB-175). A story left
  `in-review` after its PR merged looks open to the Release Gate and holds back its milestone's
  release. A partial fix keeps the story open and says so in the PR description.
- **Every PR declares what it does to its stories and which release it ships in** (BITB-420,
  enforced by PR Kind): `Completes: BITB-NNN` (status `done` in this PR, every acceptance
  criterion ticked) or `Part of: BITB-NNN` (the story stays open: owner steps or more PRs left),
  for every story in the title, plus `Release train: R<n>` (the stories' `milestone`) or `none`
  for chore/spike work outside a release. Product stories (feature, nfr, fix) always have a
  milestone. After opening the PR, push a one-line commit adding its number to each declared
  story's `prs:`. To close a story whose remaining items are someone else's, move them to a
  follow-up story and mark each one `moved to BITB-NNN`; never close it with silent unticked items.
- **A product release ships user notes:** before its Release PR merges, `release-notes/<version>/`
  holds the plain-language What's New in all 11 languages (`release-notes/README.md`,
  `docs/RELEASE_PROCESS.md` "Writing the user What's New").
- **File follow-up stories when the PR is opened, not when it merges.** Before you open (or
  materially update) a story's PR, go through the story, the diff and the PR description: known
  gaps (xfails, pinned limitations), open questions, deferred decisions, "watch this" notes,
  anything worded as "later" / "follow-up" / "out of scope for now". Give each one its own
  `BITB-NNN` story file, checked against the code so the problem statement
  is accurate, **in the same PR** (allocate IDs per the rule below). The PR description's
  *Follow-ups* section lists those IDs. Never write "follow-ups to file at merge": merge-time
  filing depends on someone remembering, and a different session usually does the merge
  (observed 2026-11-14: PR #1279 listed two "to file at merge" follow-ups that existed nowhere
  else; they became BITB-314/315 only when the owner asked). List the new IDs in the story's `follow_ups`
  front matter and in a *Follow-ups* section of its body. Re-check at merge for anything new from review.
  Owner-only steps (e.g. a live run against production) stay as unticked acceptance criteria on
  the original story instead of becoming stories, and follow the owner-action rule below.
  Example: BITB-178 → BITB-179/180/181.
- **Tell the owner about owner-only actions as soon as you know of them.** When work needs the
  owner to act before it can run or be switched on (add a secret or API key, `terraform apply`,
  provision a resource, run a `workflow_dispatch`, choose an SLO target, approve a store
  listing), do all three:
  1. Tell the user in chat **in the same turn you discover it**, in a separate "⚠️ Owner action
     needed" list with the exact step (secret name and where it goes, command, workflow name).
     Do not wait for the end-of-task summary, and do not bury it in prose.
  2. Put the same list at the **top** of the PR description under `## ⚠️ Owner action required`
     (write "None" when there is nothing), including steps that only apply after deploy.
  3. Keep each step as an unticked `Owner step:` acceptance criterion on the story.

  If a feature ships switched off until the owner acts, say so in all three places. Owner steps
  are not follow-up stories: they stay on the story that needs them.
- **When cancelling a story:** `status: cancelled` plus a one-line reason under the heading.
- **The changelog is the commit history.** The squash-merge subject (conventional commit with the
  `BITB-NNN` id and `(#PR)`) is the changelog entry; `make backlog-changelog` derives the list
  from `git log`. Do not add changelog lines anywhere. The pre-BITB-313 hand-written changelog is
  frozen in `docs/backlog/CHANGELOG-archive.md`.
- **Story IDs are sequential — allocate across `main` *and* open PRs (BITB-235).** Before
  creating a new story:
  1. `git fetch origin` and check `docs/BACKLOG_STORIES/` on **`origin/main`** — never just
     the local checkout (worktrees and parallel sessions hold stale copies; observed
     2026-10-26: PR #1215 took 241 from a stale view while open PR #1203 had claimed it two
     days earlier).
  2. Check every **open PR's** story files too — `gh pr list --state open --json number,files`
     and inspect each PR's `docs/BACKLOG_STORIES/BITB-*` additions. An open PR claiming an
     ID **owns** it even though `main` hasn't seen it yet.
  3. Take **highest claimed anywhere + 1**.
  4. **The claim is the open PR.** A story holds its ID only once its PR exists — push the
     story branch and open the PR immediately; never let a numbered story sit on a local
     branch.
- **If a collision is discovered later:** the earlier claimant (earliest PR)
  keeps the ID; the later PR renumbers *before* merge — `git mv` the story file, fix its
  title and `id:` front matter, and update **every
  in-repo `BITB-NNN` reference** (repo-wide grep, as with file renames — see Documentation
  Completeness). Commit subjects keep their historical IDs; never rewrite pushed history.
  Worked examples: 206→219, 214→218, 223..233, 236/237→239/240, 241→243. The allocation rule is
  mechanically enforced by the path-filtered `story-id-check` CI workflow (BITB-235, PR #1221),
  which fails a PR adding a story file whose ID is already claimed on the base or by another
  open PR.

### Branch & PR Hygiene

**One outcome per PR.** A PR implements stories of a single `kind` and a single release
`milestone`; `pr-kind.yml` fails a PR that mixes them. Split the work instead.

**WIP limit: at most 8 open product PRs** (labelled `kind/feature`, `kind/nfr` or `kind/fix`,
drafts excluded; owner, 2026-11-26, to be revisited). Before opening another product PR, check
the count (`gh pr list --state open --label kind/fix` etc.); above the limit, finish, merge or
close one first. `chore`/`spike` PRs do not count. `pr-kind.yml` posts a one-time warning
comment when the limit is exceeded; the number lives in `scripts/pr_kind.py` (`WIP_LIMIT`).

**Never push to a branch that has a closed or merged PR.** If the PR for
a branch has been closed or merged, that branch is done. Create a new
branch (from `main`) for any further work, even if it's related. Pushing
to a dead branch causes confusion and orphaned commits.

**Always open a PR after committing work to a feature branch.** Whenever
you commit and push changes to a `claude/*`, `feature/*`, or `fix/*`
branch, immediately open a pull request against `main` (or update the
existing open PR if one already exists for that branch). Do not leave
commits sitting on a branch without an active PR — work that is not in a
PR is invisible to review and CI.

**If CI doesn't trigger after pushing or opening a PR, check for merge
conflicts first.** GitHub does not run workflows on a PR with unresolved
merge conflicts. Symptoms: empty `get_check_runs` result that stays
empty for more than a minute or two; the PR page shows "This branch has
conflicts that must be resolved." Resolution: rebase or merge `main`
into the branch (`git fetch origin && git merge origin/main`), resolve
conflicts, push — CI will start. Don't sit waiting for a CI signal that
will never arrive.

**Before dispatching a build, scan open PRs for an existing implementation of
the story.** The story-ID check (BITB-235) guards ID *claims*, not
implementations: a parallel session may already have an in-flight PR
implementing the same story. Run `gh pr list --state open` and grep the
open PRs' titles/files for the story ID before handing a build brief to an
agent; an open PR already implementing the story blocks the dispatch —
complete it or close it first. (Observed 2026-11-08: BITB-261 was built
twice in parallel sessions — PR #1251 vs PR #1253 — because nobody checked;
one implementation was discarded and the other cherry-picked its ideas,
pure waste of a build cycle.)

### Documentation Completeness

**A new script, tool, or workflow is not "done" until its usage is documented —
in the same commit.** Writing the script and updating the docs are one task,
not two. Before committing a new `scripts/*` file or workflow:

- **The zero-to-running test:** could someone with repo access but *none* of
  your session context go from nothing to a successful run using only the
  README? Every prerequisite (credentials, RBAC roles, extensions), every run
  method, and every reference to the new file must be in place.
- **When you touch the README at all, re-scan it for the thing you just
  added.** Point-fixes to one section while a new artifact stays undocumented
  elsewhere in the same file is the classic failure (observed 2026-10-22: the
  SPN creation script shipped with only a passing mention in a secrets table,
  its 6 RBAC roles undocumented, and the section that *did* exist still
  listed only 4 roles).
- **A file rename requires a repo-wide reference grep** (`grep -rn "<old-name>"
  --exclude-dir=.git .`), not a grep of the file you just edited. Markdown
  links, comments, and cross-references live in files you weren't touching.

### Reproducible Repo Analyses

**Any repo/process analysis whose numbers get published or committed
(docs, dashboards, content, PR descriptions) must be reproducible from
the analysis tooling whenever feasible** — `tools/repo-metrics/` for
productivity/history questions, `tools/audit-metrics/` for audit trends.
If answering a question required a one-off `git log` dig (a new
attribution, a milestone date, a per-era breakdown), codify it into the
script as a normal report section before (or along with) publishing the
numbers, so the next monthly run keeps them fresh instead of letting a
hand-computed snapshot rot. Hand-mined numbers are acceptable only for
throwaway exploration, or where the source isn't in this repo's history;
cite the exact command in that case.

## Architecture Patterns

### Provider Abstraction (api/providers/)

Abstract base classes `LLMProvider` and `EmbeddingProvider` in `base.py`.
Factory functions in `factory.py` use `match/case` to create providers
by name.

- **LLM providers:** Claude, Ollama, OpenRouter
- **Embedding providers:** Azure OpenAI, Ollama
- **DI:** `LLMProviderDep` and `EmbeddingProviderDep` FastAPI dependency
  annotations with `lru_cache()` singletons

### Multi-Language / Translation System

**Single source of truth:** `api/utils/translation_registry.py`

Each language gets:

- `ENGLISH_TO_<LANGUAGE>` dict (66 books, English name -> localized name)
- Optional **citation forms** for grammatically inflected languages (e.g., Italian "Genesi" vs "della Genesi")
- **Aliases** dict for common abbreviations and variant names

Adding a new language:

1. Add `ENGLISH_TO_<LANGUAGE>` dict in `translation_registry.py`
2. Add aliases dict (abbreviations, variant spellings)
3. Optionally add citation forms (for grammatical languages)
4. The verse parser regex auto-updates from the registry
5. Update `book_names.py` reverse mapping
6. Add frontend translations in `frontend/messages/<locale>.json`
7. Add locale to `frontend/src/i18n/routing.ts`
8. Update Android string resources in `android/app/src/main/res/values-<locale>/`

**Supported UI languages (frontend):** en, it, de, es, fr, pt, ar, ru, zh, hi, ko

### Verse Detection / Parsing

Verse references are detected in three places (must stay in sync):

| Platform | File | Notes |
| ---------- | ------ | ------- |
| Backend | `api/utils/verse_parser.py` | Builds regex from `ALL_BOOK_NAMES` (translation_registry). Canonical. |
| Frontend | `frontend/src/lib/versePatterns.ts` | Multi-word book names, CJK no-space patterns, guillemet `<<>>` support |
| Android | `android/.../ChatMessageItem.kt` | Regex with connector words (`of`, `de`, `van`, `ke`, `al`), CJK + guillemet |

**CJK-specific:** Chinese/Korean book names have no space between name
and chapter number. Chinese also uses guillemet notation `<<BookName>>`.

### Verse Grounding & Citation Resolution

Post-generation grounding (`api/chat/verse_grounding.py`) rewrites an LLM's inline
verse quote to the canonical DB text. It only acts on a quote that **(a)** parses to
a reference via `extract_all_references` / `extract_inline_quotes` **and (b)** resolves
to DB text for the user's translation. If either fails — e.g. a parenthesized
reference the parser misses, or a translation with no rows — it no-ops as
`reason=unresolved` and the model's (possibly wrong) text is shown unchanged.

> **Pure-function tests that feed canonical text directly will hide integration
> bugs in the parse → resolve → ground path.** Always add an integration test
> through `chat()` / `chat_stream()` (mock `search_service.get_verse`) for any
> grounding or parser change, and assert the cited verse is both *resolved* and
> *corrected* — across languages, per the rule above.

## Common Pitfalls

1. **DATABASE_URL required for DB tests** - Most unit tests mock the DB,
   but integration tests need a real PostgreSQL with pgvector extension
2. **Verse regex is multilingual — test ALL 11 languages, not just English.**
   Chinese/Korean need no-space handling; references are commonly wrapped in
   `( )` `[ ]` or fullwidth `（ ）`. The backend `_VERSE_PATTERN` uses a
   *positive-whitelist* lookbehind: a wrapped reference was once silently dropped
   (so it never resolved from the DB and grounding became a no-op), while the
   frontend/Android use a *letter-negative* boundary and didn't share the bug.
   Keep the three parsers in sync **by boundary behaviour**, not just book lists;
   always test parenthesized + CJK/fullwidth-punctuation citations.
   The backend whitelist also covers closing brackets/quotes (BITB-189), so
   `「…」约翰福音3:16` parses with no space; BITB-267 adds `*` (bold `**John 3:16**`), hyphen/dashes
   and `¿` `¡` as accepted starts (letter/digit/underscore-glued starts stay rejected).
   BITB-524 adds Chinese/fullwidth punctuation and ASCII `, . ; : ! ?` (`，约翰福音3:16`); `-` and `.`
   do not open a reference straight after a digit 1-3 (`1.John`). The marks every suite checks are
   `reference_opening_punctuation` in `tests/fixtures/verse_grammar.json`. Quote pairing
   (`_PAIRING_PATTERN`) does not use these BITB-524 additions yet (BITB-561)
3. **Three verse parsers must stay in sync** - Changes to verse detection
   must be mirrored across backend, frontend, and Android
4. **Translation registry is the source of truth** - Never hardcode book
   names elsewhere; always derive from `translation_registry.py`
5. **Pre-commit hooks need NVM** - The ESLint hook sources NVM to find the correct Node.js version
6. **`make format`** - Run this before committing to auto-fix formatting issues
7. **Frontend excludes** - Pre-commit trailing-whitespace and
   end-of-file-fixer exclude `frontend/` (handled by Prettier instead)
8. **Android string validation** - CI checks that all strings in `values/strings.xml` exist in every locale directory
9. **Never push to closed/merged PR branches** - Always create a fresh branch from `main` for new work
10. **`chore:` hides from changelog** - Asset, graphic, and UI changes that users can see must use `feat:`, not `chore:`. Using `chore:` for user-visible work causes the change to be silently dropped from release notes by release-please (see Git Conventions → Choosing the right type)
11. **Check every `az` command against the real CLI** - A wrong flag only fails when the
    command finally runs (BITB-372: `az acr show-usage --registry` failed in production, the
    flag is `--name`). Run `make az-lint` (needs `pip install azure-cli`) before proposing or
    reviewing any new `az` command; `az-lint.yml` (BITB-374) enforces it in CI. Details in
    `docs/CONTRIBUTING.md` -> *Azure CLI command lint*
12. **No verse regex on iOS (BITB-087, BITB-059)** - The iOS client has no verse parser:
    it renders the server `citations` spans by their verified UTF-16 offsets, else by literal
    `text` + `occurrence` search.
    `scripts/check_ios_no_verse_regex.sh` (run in `ios-ci.yml`) fails any non-test Swift
    source using `NSRegularExpression`, `Regex`, `.regularExpression` or a chapter:verse
    regex literal. Never add a fourth parser.
