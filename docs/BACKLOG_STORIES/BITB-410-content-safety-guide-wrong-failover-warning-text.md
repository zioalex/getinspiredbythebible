---
id: BITB-410
status: done
priority: P3
kind: chore
milestone: R1
size: XS
created: 2026-12-10
prs: [1408]
---

# BITB-410: Content-Safety Guide Quotes a Startup Warning the App Never Logs

## Problem

`docs/HOW-TO-ENABLE-CONTENT-SAFETY.md` (*Production wiring (BITB-288)*, step 5) told the owner
to check that the startup warning `Content safety ml_only: no OPENAI_API_KEY ...` is gone. The
app has never logged that text. The real warning, in `api/utils/content_safety.py`, is
`Content safety ml_only: no configured ML failover hop (chain=...; OPENAI_API_KEY or Azure
Content Safety settings missing) ...`. A log search for the documented text always comes back
empty, so it "passes" whether or not the key is wired. The BITB-288 Problem statement quoted the
same wrong text.

The same step also said "force a Llama Guard failure on a staging revision", but the backend runs
in single-revision mode, so there is no staging revision, and the guide gave no procedure.

## Acceptance criteria

- [x] The guide quotes the real warning, with the `make az-logs-backend-query` command to search
      for it.
- [x] The guide gives the forced-failover procedure used for BITB-288 on 2026-12-10:
      - the `LLAMA_GUARD_TOTAL_BUDGET_SECONDS=0.01` toggle;
      - the Prod Monitor *ML safety path probe*;
      - the `AppMetrics` query for `content_safety.failover_total`, with its ingestion delay;
      - the revert.
- [x] The `az` commands in the new text are checked: `scripts/check_az_commands.py` reports 0
      findings against azure-cli 2.94.1. The `az monitor log-analytics query` command is the
      exception: the linter skipped it because the `log-analytics` extension could not be
      installed in the build sandbox. It is the same command the owner ran successfully on
      2026-12-10.
- [x] The BITB-288 Problem statement quotes the real warning.
