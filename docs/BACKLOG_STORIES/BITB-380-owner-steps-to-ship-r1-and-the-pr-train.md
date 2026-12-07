---
id: BITB-380
status: todo
priority: P1
kind: chore
size: M
created: 2026-12-02
---

# BITB-380: Owner Checklist — Steps Only the Owner Can Do to Ship R1 and Land the PR Train

## Why

The merge train of 2026-12-02 merged every green PR and fixed the broken ones. What is left can only be
done by the owner: secrets, Azure and Play Console settings, paid runs, live checks after deploy, and
product decisions. This story collects them in the order they unblock each other, so none is lost in a
PR description. Tick each box here (and on the story it belongs to) when done.

## 1. Unblock R1 ("Safe and secure chat")

**Scope decision (2026-12-07):** the three P3 hardening stories BITB-348, BITB-349 and BITB-351 moved from
R1 to R2 so R1 can ship without them. R1 now has six open stories, listed below with what each still needs.

- [ ] **Llama Guard root cause (BITB-321, after #1313 deployed):** read the
      `Llama Guard API returned malformed response shape` log fields (`finish_reason`, `upstream_provider`,
      `has_reasoning`, token usage), or capture one direct OpenRouter response with your key; then
      `make az-chat-stream-errors DAYS=1`. Hand the finding to a session for the real fix.
- [ ] **Safety golden set (BITB-322, after #1325 merges):** Actions → *Safety Golden Set* → Run workflow
      (paid API, owner-only) on the 352-case dataset; ratify or adjust the thresholds (crisis ≥ 0.75,
      threat ≥ 0.75, hate ≥ 0.75, Bible FP ≤ 0.25); record the results on BITB-293.
- [ ] **OpenAI moderation failover (BITB-288):** roll it out once the golden-set results above clear it
      (#1324 records why it is held).
- [ ] **Azure Content Safety (BITB-294, #1323 ships it off):** choose `azure_content_safety_sku` (F0 or S0),
      confirm the service is offered in `northeurope` (else set `azure_content_safety_location`), wait for
      BITB-353 (privacy policy disclosure) to merge, then set `enable_azure_content_safety = true` in
      `deployment/terraform.tfvars`, merge, and check the startup log has no "azure … incomplete" warning.
- [ ] **Keyword fallback decisions (BITB-360, from #1336):** (1) should third-person messages ("Was Judas
      suicidal?", "My mom is suicidal") keep getting the compassionate card? (2) should threat victims
      ("Mi padre quiere matarme") get the card, a block, or a dedicated victim-safety response?

## 2. Ship R1

v1.63.0 was tagged and published on 2026-12-03 with the Release Gate red (R1 still open), so it went out
with no product notes and no user What's New. R1 is still unreleased. Updated 2026-12-07.

- [ ] Close the stories that shipped but are still `in-review`, each in its own `docs(backlog)` PR:
      BITB-175, BITB-252, BITB-299 and BITB-300 (their code is in v1.63.0). The user What's New only
      announces `done` stories (BITB-388), and the Release Gate counts them as open.
- [ ] When R1's stories are done, the *Draft user release notes* workflow opens
      `docs(release): user What's New for vX.Y.Z` on its own. Since BITB-388 it lists only stories whose PR
      merged after the previous release tag, so nothing already shipped is announced again. Review the
      English, spot-check two languages, merge it **before** the Release PR.
- [ ] Merge the Release PR (**#1376**, `chore(main): release 1.63.1`, held by the Release Gate) only when
      R1 is done, or add the `release/hotfix` label for an urgent fix. Do not merge it for a docs-only
      release: v1.63.1 contains no user-facing change.

## 3. Checks after deploy (merged PRs whose effect only shows live)

- [ ] **SEO (BITB-300, #1301):** run `bash scripts/seo-live-check.sh` (one `<h1>` on `/en`, new meta
      description length); submit the sitemap in Google Search Console and Bing Webmaster Tools; record the
      Search Console indexed-page count on BITB-300 (baseline for BITB-301/302).
- [ ] **SEO decision:** keep Cloudflare's managed `robots.txt` blocking AI crawlers (`ai-train=no`), or
      allow AI *search* bots (dashboard setting, no code).
- [ ] **Postgres alerts (BITB-232, #1340):** test-fire the pre-grow alert (Azure portal → "Test action
      group" on `ops_email`) and the tripwire (Actions → *Prod Deploy Drift* → `force_alert=true`); confirm
      both reach Telegram.
- [ ] **Export scripts (BITB-338, #1314):** rerun the commands from the feedback notification e-mail and
      confirm `make export-feedback` connects to production.
- [ ] **ACR purge (BITB-373, #1351):** Actions → *ACR Purge* → Run workflow (dry run is the default) and
      confirm "Registry usage before" passes.
- [ ] **Worktree cleanup (BITB-377, #1356):** on the machine with the old worktrees, run
      `make clean-worktrees ARGS="--under .claude/worktrees --sizes"`, review, then `--apply
      --delete-branches`, then `--apply --review --include-keep`.

## 4. PRs fixed but deliberately not merged — review them

- [ ] **#1312 (R2, language change starts a new chat):** decide the Portuguese variant (pt-PT, pt-BR or
      split) for BITB-335; send a screenshot, phone model and font/display size for BITB-332.
- [ ] **#1365 (Python 3.15): cannot ship yet.** `lingua-language-detector==2.2.0` has no Python 3.15
      build, so the backend does not install on 3.15. Dependabot now skips Python minor bumps on `/api`
      (#1380, BITB-386); **close #1365**. When lingua ships 3.15 wheels, remove the ignore (BITB-386).
- [ ] **#1371 (replaces #1317), #1338, #1306:** fixed or rebased; merge when green. (#1319 merged.)

## 5. Store and process settings

- [ ] **Play Console:** add store listings for it, de, es, fr, pt-BR, ar, ru, zh-CN, hi and ko, plus their
      `android/fastlane/metadata/android/<locale>/` folders, so the translated What's New reaches Play.
- [ ] **Required checks:** decide whether *Release Gate (BITB-367)* and *PR Kind Check (BITB-366)* become
      required in the `main` ruleset (today they advise; a merge can bypass them).
- [ ] **WIP limit:** revisit the limit of 8 open product PRs (`WIP_LIMIT` in `scripts/pr_kind.py`).

## Acceptance criteria

- [ ] Every box above is ticked or explicitly dropped with a one-line reason.
- [ ] R1 is released with its user What's New in all 11 languages.
