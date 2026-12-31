---
id: BITB-518
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-27
depends_on: [BITB-516]
---

# BITB-518: Scheduled Production Check That Every Translation Still Has Every Chapter

**Prompted by:** BITB-516. `cuv` and `krv` were missing a whole book each in production for months and
nothing noticed: the deploy audit added by BITB-516 only runs when the seed jobs run.

## Problem

`audit_translation_chapters.py --db --all` runs in `seed-database-post`, which runs only when the Bible
scripts change or someone dispatches it. A gap that appears between deploys (a restore, a manual edit, a
partial load) stays hidden until a page 500s. BITB-460 covers the topic references through the public
API; it does not check the database itself, and it needs no credentials, so it stays a separate story.

## Requirements

1. A scheduled (weekly) and `workflow_dispatch` workflow that runs `audit_translation_chapters.py --db --all`
   against production, using the same credential and firewall pattern as `azure-deploy.yml`
   (`seed-database-post`) and `db-firewall-cleanup.yml`.
2. Fail (exit 1) on any gap; write the report to the job summary. A telegram alert on pass-to-fail,
   like `prod-monitor.yml`.
3. Document it in `docs/CONTRIBUTING.md` -> *Scheduled workflows*.
4. Also run `audit_translation_chapters.py --embeddings --all` (BITB-519). Set `pipefail` on any step
   that pipes an audit into `tee`, or its failure is lost.

## Acceptance criteria

- [ ] Runs on schedule and by hand; a gap fails the run and alerts
- [ ] Verses without embeddings fail the run too
- [ ] Reuses the existing deploy credentials; no host or password literal in the workflow
- [ ] **Owner step:** confirm the runner may reach the database (firewall rule or service tag)
