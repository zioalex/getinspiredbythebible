# Repo productivity report

*Generated 2027-01-01 by `tools/repo-metrics/` — history 2026-01-18 → 2027-01-01. Interactive dashboard: [index.html](./index.html).*

## Headline

| Metric | Value |
|---|---|
| Units of work landed on main (PRs + direct commits, release bumps excluded) | **1,321** |
| Calendar span | 349 days (260 active — 74%) |
| Code lines added / deleted | +382,176 / −36,985 (net +345,191) |
| Releases shipped | 104 |
| fix : feat ratio | **1.64** |
| Same-day hotfix releases (<24h after previous) | 29 |
| Regression fixes (fix ≤7 days after related feat) | 262 (114 same-scope) |
| Fix chains (≥2 fixes, same scope, ≤7-day gaps) | 50 |
| Reverts | 2 |

## Velocity

| Phase | Units | Active days | Units/active day | feat | fix | fix:feat | Code +/− |
|---|---|---|---|---|---|---|---|
| Pre-launch (→ v0.1.0, 2026-05-02) | 396 | 77/104 | 5.14 | 76 | 164 | 2.16 | +95,585 / −15,378 |
| Post-launch | 925 | 181/245 | 5.11 | 177 | 251 | 1.42 | +286,591 / −21,607 |

Work landed by type:

| Type | Count |
|---|---|
| fix | 415 |
| build | 257 |
| feat | 253 |
| docs | 158 |
| ci | 106 |
| chore | 50 |
| other | 43 |
| test | 24 |
| refactor | 7 |
| perf | 7 |
| revert | 1 |

## Churn & rework

Overall churn ratio (deleted/added code lines): **0.097** — 10% of written code was later removed or rewritten.

Top fix chains (bursts of fixes on one scope):

| Scope | Fixes | Window | PRs |
|---|---|---|---|
| android | 34 | 2026-04-27 → 2026-05-20 | [#439](https://github.com/zioalex/getinspiredbythebible/pull/439), [#452](https://github.com/zioalex/getinspiredbythebible/pull/452), [#453](https://github.com/zioalex/getinspiredbythebible/pull/453), [#454](https://github.com/zioalex/getinspiredbythebible/pull/454), [#457](https://github.com/zioalex/getinspiredbythebible/pull/457), [#458](https://github.com/zioalex/getinspiredbythebible/pull/458), [#455](https://github.com/zioalex/getinspiredbythebible/pull/455), [#459](https://github.com/zioalex/getinspiredbythebible/pull/459) +26 more |
| api | 24 | 2026-11-27 → 2026-12-28 | [#1313](https://github.com/zioalex/getinspiredbythebible/pull/1313), [#1320](https://github.com/zioalex/getinspiredbythebible/pull/1320), [#1321](https://github.com/zioalex/getinspiredbythebible/pull/1321), [#1336](https://github.com/zioalex/getinspiredbythebible/pull/1336), [#1392](https://github.com/zioalex/getinspiredbythebible/pull/1392), [#1391](https://github.com/zioalex/getinspiredbythebible/pull/1391), [#1397](https://github.com/zioalex/getinspiredbythebible/pull/1397), [#1394](https://github.com/zioalex/getinspiredbythebible/pull/1394) +16 more |
| api | 12 | 2026-11-04 → 2026-11-18 | [#1239](https://github.com/zioalex/getinspiredbythebible/pull/1239), [#1241](https://github.com/zioalex/getinspiredbythebible/pull/1241), [#1249](https://github.com/zioalex/getinspiredbythebible/pull/1249), [#1250](https://github.com/zioalex/getinspiredbythebible/pull/1250), [#1276](https://github.com/zioalex/getinspiredbythebible/pull/1276), [#1261](https://github.com/zioalex/getinspiredbythebible/pull/1261), [#1286](https://github.com/zioalex/getinspiredbythebible/pull/1286), [#1278](https://github.com/zioalex/getinspiredbythebible/pull/1278) +4 more |
| android | 12 | 2026-03-07 → 2026-03-28 | [#252](https://github.com/zioalex/getinspiredbythebible/pull/252), [#298](https://github.com/zioalex/getinspiredbythebible/pull/298), [#295](https://github.com/zioalex/getinspiredbythebible/pull/295), [#303](https://github.com/zioalex/getinspiredbythebible/pull/303), [#304](https://github.com/zioalex/getinspiredbythebible/pull/304), [#313](https://github.com/zioalex/getinspiredbythebible/pull/313), [#341](https://github.com/zioalex/getinspiredbythebible/pull/341), [#346](https://github.com/zioalex/getinspiredbythebible/pull/346) +4 more |
| ios | 11 | 2026-12-19 → 2026-12-30 | [#1453](https://github.com/zioalex/getinspiredbythebible/pull/1453), [#1456](https://github.com/zioalex/getinspiredbythebible/pull/1456), [#1455](https://github.com/zioalex/getinspiredbythebible/pull/1455), [#1459](https://github.com/zioalex/getinspiredbythebible/pull/1459), [#1475](https://github.com/zioalex/getinspiredbythebible/pull/1475), [#1487](https://github.com/zioalex/getinspiredbythebible/pull/1487), [#1565](https://github.com/zioalex/getinspiredbythebible/pull/1565), [#1570](https://github.com/zioalex/getinspiredbythebible/pull/1570) +3 more |
| api | 10 | 2026-10-09 → 2026-10-25 | [#1139](https://github.com/zioalex/getinspiredbythebible/pull/1139), [#1145](https://github.com/zioalex/getinspiredbythebible/pull/1145), [#1148](https://github.com/zioalex/getinspiredbythebible/pull/1148), [#1166](https://github.com/zioalex/getinspiredbythebible/pull/1166), —, [#1182](https://github.com/zioalex/getinspiredbythebible/pull/1182), [#1180](https://github.com/zioalex/getinspiredbythebible/pull/1180), [#1171](https://github.com/zioalex/getinspiredbythebible/pull/1171) +2 more |
| android | 10 | 2026-05-30 → 2026-06-22 | [#648](https://github.com/zioalex/getinspiredbythebible/pull/648), [#661](https://github.com/zioalex/getinspiredbythebible/pull/661), [#689](https://github.com/zioalex/getinspiredbythebible/pull/689), [#692](https://github.com/zioalex/getinspiredbythebible/pull/692), [#694](https://github.com/zioalex/getinspiredbythebible/pull/694), [#722](https://github.com/zioalex/getinspiredbythebible/pull/722), [#740](https://github.com/zioalex/getinspiredbythebible/pull/740), [#743](https://github.com/zioalex/getinspiredbythebible/pull/743) +2 more |
| ops | 6 | 2026-04-26 → 2026-04-30 | [#435](https://github.com/zioalex/getinspiredbythebible/pull/435), [#436](https://github.com/zioalex/getinspiredbythebible/pull/436), [#462](https://github.com/zioalex/getinspiredbythebible/pull/462), [#464](https://github.com/zioalex/getinspiredbythebible/pull/464), [#465](https://github.com/zioalex/getinspiredbythebible/pull/465), [#466](https://github.com/zioalex/getinspiredbythebible/pull/466) |
| ci | 5 | 2026-03-04 → 2026-03-08 | [#224](https://github.com/zioalex/getinspiredbythebible/pull/224), [#225](https://github.com/zioalex/getinspiredbythebible/pull/225), [#231](https://github.com/zioalex/getinspiredbythebible/pull/231), [#232](https://github.com/zioalex/getinspiredbythebible/pull/232), [#264](https://github.com/zioalex/getinspiredbythebible/pull/264) |
| frontend | 5 | 2026-03-09 → 2026-03-10 | [#285](https://github.com/zioalex/getinspiredbythebible/pull/285), [#287](https://github.com/zioalex/getinspiredbythebible/pull/287), [#289](https://github.com/zioalex/getinspiredbythebible/pull/289), [#290](https://github.com/zioalex/getinspiredbythebible/pull/290), [#294](https://github.com/zioalex/getinspiredbythebible/pull/294) |

Hotspot files (code files touched by the most units of work):

| File | Changes |
|---|---|
| `frontend/package.json` | 133 |
| `.github/workflows/azure-deploy.yml` | 110 |
| `api/config.py` | 79 |
| `Makefile` | 64 |
| `android/app/src/main/res/values/strings.xml` | 61 |
| `api/chat/service.py` | 60 |
| `.github/workflows/android-ci.yml` | 59 |
| `android/app/src/main/res/values-fr/strings.xml` | 58 |
| `android/app/src/main/res/values-it/strings.xml` | 58 |
| `android/app/src/main/res/values-pt/strings.xml` | 58 |
| `android/app/src/main/res/values-de/strings.xml` | 58 |
| `android/app/src/main/res/values-ar/strings.xml` | 58 |
| `android/app/src/main/res/values-es/strings.xml` | 58 |
| `android/app/src/main/kotlin/org/voxquieta/app/presentation/viewmodels/ChatViewModel.kt` | 55 |
| `frontend/messages/en.json` | 50 |

## Quality & errors

Monthly fix vs feat:

| Month | feat | fix | fix:feat |
|---|---|---|---|
| 2026-01 | 2 | 17 | 8.5 |
| 2026-02 | 23 | 50 | 2.17 |
| 2026-03 | 46 | 58 | 1.26 |
| 2026-04 | 5 | 37 | 7.4 |
| 2026-05 | 35 | 48 | 1.37 |
| 2026-06 | 18 | 31 | 1.72 |
| 2026-07 | 33 | 39 | 1.18 |
| 2026-08 | 14 | 15 | 1.07 |
| 2026-09 | 22 | 15 | 0.68 |
| 2026-10 | 17 | 27 | 1.59 |
| 2026-11 | 14 | 30 | 2.14 |
| 2026-12 | 23 | 48 | 2.09 |
| 2027-01 | 1 | 0 | 0.0 |

Production-incident proxies: 29 same-day hotfix releases out of 104 total; 2 reverts.

- 2026-03-14 revert: revert DB backup retention to 7 days and disable geo-redundant backup [#321](https://github.com/zioalex/getinspiredbythebible/pull/321)
- 2026-05-07 revert: restore manifest + build.gradle.kts to pre-AD_ID-fix state [#491](https://github.com/zioalex/getinspiredbythebible/pull/491)

Most bug-prone scopes (by fix count):

| Scope | Total units | feat | fix |
|---|---|---|---|
| android | 150 | 55 | 79 |
| api | 113 | 30 | 70 |
| frontend | 44 | 12 | 27 |
| ci | 35 | 6 | 25 |
| ios | 43 | 18 | 15 |
| web | 24 | 12 | 12 |
| opencode | 24 | 6 | 8 |
| deploy | 12 | 2 | 8 |
| ops | 9 | 1 | 7 |
| infra | 13 | 4 | 5 |

## Process timeline

Dated process changes, mined from the first/last commit touching each marker file, aligned with the monthly fix:feat series. Correlation, not causation: months are confounded (launch freezes, platform pushes), a partial month distorts the ratio, and a change's effect may land pre-merge where these numbers can't see it. — means the month had no feats to divide by.

| Date | Process change | fix:feat month before | month of | month after |
|---|---|---|---|---|
| 2026-01-20 | Structured agent context file introduced (CLAUDE.md → AGENTS.md) | — | 8.5 | 2.17 |
| 2026-03-03 | opencode multi-agent harness introduced | 2.17 | 1.26 | 7.4 |
| 2026-05-02 | Conventional commits enforced + release-please automation | 7.4 | 1.37 | 1.72 |
| 2026-06-08 | Plan→Build→Verify relay codified as the default workflow | 1.37 | 1.72 | 1.18 |
| 2026-07-03 | Adversarial risk audit: playbook, /risk-audit command, baseline report | 1.72 | 1.18 | 1.07 |
| 2026-07-03 | Self-measuring productivity metrics tooling added | 1.72 | 1.18 | 1.07 |
| 2026-12-31 | opencode config last touched (harness parked) | 2.14 | 2.09 | 0 |

## Models & harness

Of 1,790 commits in the full graph, 252 are automation bots; of the rest, **1,047 (68%) carry an AI co-author trailer**. Per-commit Co-Authored-By trailers across all commits (branch commits included; release/dependabot bot commits counted separately). Absence of a trailer does not prove no AI was involved — early history under-reports.

| Model / author | Commits | feat | fix | About |
|---|---|---|---|---|
| Claude (unversioned) | 664 | 161 | 247 | Commits co-authored as plain 'Claude' via Claude Code before version names were recorded in trailers. |
| human/unattributed | 491 | 69 | 126 |  |
| Claude Opus 4.5 | 168 | 42 | 69 | Anthropic's frontier Opus-tier model (released Nov 2025) — the strongest reasoning/agentic tier of its generation; workhorse of this repo's pre-launch phase. |
| Android Dev alias | 57 | 21 | 26 | Commit persona used by the opencode Android subagents (`android-dev@bibleinspiration.app`). |
| Claude Opus 4.6 | 56 | 11 | 30 | Opus-tier successor (early 2026) with adaptive thinking and a 1M-token context window; used in the later phase and as the opencode orchestrator. |
| GitHub Copilot | 25 | 1 | 17 | GitHub's autonomous coding agent (copilot-swe-agent) — assigned issues/PRs directly on GitHub. |
| Claude Sonnet 5 | 22 | 5 | 9 |  |
| Claude Sonnet 5.6 | 21 | 1 | 6 |  |
| Claude Sonnet 4.6 | 11 | 3 | 4 | Sonnet-tier successor (early 2026); the 'build' model in the Plan→Build→Verify relay documented in AGENTS.md. |
| Claude Sonnet 4.5 | 9 | 0 | 0 | Mid-tier Anthropic model balancing speed and capability; used for implementation-heavy subtasks. |
| Claude Sonnet 5.5 | 6 | 0 | 0 |  |
| Claude Opus 5 | 3 | 0 | 0 |  |
| Claude Fable 5 | 3 | 0 | 0 |  |
| Claude Opus 5.5 | 1 | 0 | 0 |  |
| Claude (moonshotai/kimi-k2.5) | 1 | 1 | 0 | A third-party model (Moonshot Kimi K2.5) driven through a Claude-Code-style harness. |

- **Claude Code** — AGENTS.md context file; Plan→Build→Verify relay across models; Claude Co-Authored-By trailers. Models: Claude Opus (plan + verify), Claude Sonnet (build).
- **opencode** — opencode.json multi-agent config (orchestrator + specialist subagents). Models: gemma-4-26b, llama-cpp/gemma-4-26b, openrouter/deepseek/deepseek-v3.2-exp, openrouter/z-ai/glm-5.3.
- **GitHub Copilot coding agent** — 25 commits co-authored by Copilot / copilot-swe-agent[bot].

## Codebase health

| Component | Files | LOC | Test files | Test LOC |
|---|---|---|---|---|
| android | 298 | 46,535 | 91 | 17,786 |
| api | 326 | 109,086 | 190 | 68,811 |
| ci | 56 | 11,932 | 1 | 686 |
| data | 7 | 0 | 0 | 0 |
| docs | 706 | 103,114 | 0 | 0 |
| frontend | 328 | 62,709 | 123 | 23,831 |
| infra | 27 | 8,602 | 0 | 0 |
| root | 277 | 17,990 | 11 | 6,138 |
| scripts | 153 | 42,371 | 52 | 15,896 |
| tools | 23 | 4,675 | 3 | 664 |

Leftover cruft (candidates for deletion):

- `frontend/src/components/ChapterModal.test.tsx.backup`
- `scripts/load_bible.py.backup`

## Run-over-run

| Snapshot | Units | fix:feat | Net code LOC | Releases | Regression fixes |
|---|---|---|---|---|---|
| 2026-07-03 | 610 | 1.88 | 105,514 | 67 | 158 |
| 2026-07-04 | 618 | 1.81 | 112,736 | 67 | 159 |
| 2026-07-13 | 670 | 1.76 | 120,179 | 80 | 169 |
| 2027-01-01 | 1,321 | 1.64 | 345,191 | 104 | 262 |

## Methodology

- One *unit of work* = one first-parent commit on `main`: a squash-merged PR, a merge commit (pre-squash era), or a direct commit (earliest era). `release-please` version-bump PRs are excluded from work counts.
- Line counts exclude generated files (lockfiles, CHANGELOG) and `data/`; docs (`.md`) are counted separately from code.
- *Regression fix* = a `fix` landing ≤7 days after a `feat` with the same scope or touching a shared code file — a proxy, not a verdict.
- *Hotfix release* = a patch release tagged <24 h after the previous release.
- Regenerate with `make repo-metrics`.
