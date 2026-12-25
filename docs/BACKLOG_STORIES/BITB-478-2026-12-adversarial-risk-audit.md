---
id: BITB-478
status: done
priority: P2
kind: chore
size: S
created: 2026-12-25
prs: [1497]
---

# BITB-478: 2026-12 adversarial risk audit + metrics refresh

## Chore

Run the recurring adversarial architecture & risk audit (the `/risk-audit` workflow:
the `risk-audit` skill, the `risk-auditor` subagent, `docs/AUDIT_PLAYBOOK.md`) and record
its output. Read-only with respect to code — the only changes are the dated report under
`docs/audits/` and the metrics refresh.

## What was done

- Five parallel `risk-auditor` passes (api, frontend, android, ios, infra), then every
  CRITICAL/HIGH hand-verified by reading the cited code.
- New report `docs/audits/2026-12-adversarial-audit.md`: **65 open findings**
  (2 CRITICAL, 22 HIGH, 25 MEDIUM, 16 LOW), **32 NEW / 33 STILL OPEN** vs the 2026-07
  baseline; weighted risk score **149 → 196**.
- `make audit-metrics` refresh of `docs/audits/metrics/` (snapshot `history/2026-12-24.json`,
  `report.md`, `index.html`). The metrics parser is the machine check on the severity tallies
  and confirms them (no template drift, 0 unmarked findings).

## Acceptance criteria

- [x] Dated report written to `docs/audits/2026-12-adversarial-audit.md` following the
      output protocol (exec summary, load-bearing strengths, findings by category with stable
      IDs, resolved-since-last section, verdict).
- [x] Every finding marked NEW / STILL OPEN / RESOLVED vs the previous report.
- [x] `make audit-metrics` run; metrics committed alongside the report; tallies machine-verified.
- [x] No code changed; nothing outside `docs/audits/` (plus this story) touched.

## Out of scope

Fixing the findings. Filing per-finding `BITB-NNN` stories (the playbook's report-lifecycle
step) is left for a separate triage decision by the owner.

## Follow-ups

None filed yet — see *Out of scope*.
