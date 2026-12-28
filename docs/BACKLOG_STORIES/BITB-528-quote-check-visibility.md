---
id: BITB-528
status: in-progress
priority: P2
kind: chore
size: S
prs: [1543]
created: 2026-12-28
depends_on: [BITB-502, BITB-513]
---

# BITB-528: Show Kept and Replaced Quotes on the Dashboard and in the Weekly Email

**Prompted by:** the owner, on BITB-513 (2026-12-28).

## Problem

The quote check changes answers in two ways: it replaces an altered quote with the real verse, or
(BITB-513) keeps a quote that is not the verse and shows the real verse beside it. Both are only in the
raw metric `chat.verse_grounding.corrections` and in log lines. The dashboard and the weekly email show
only the log-only mismatches of BITB-502. The owner needs these numbers to decide on the marker trial.

## Plan

- **Storage:** count both per day, language and book in `loose_quote_mismatch_daily`, with the new
  reasons `kept` and `replaced`. No migration. Counts only, no text; same bounded background write.
- **Weekly email:** a section "Scripture quotes corrected" under the log-only one, with totals, change
  against the previous week, language, book and outcome, and where to read examples. The log-only
  section does not count these rows.
- **Workbook:** a panel with counts from the metric by language, book and reason, and the latest
  example log lines.

Removed quotes beside a verse we have no text for (reason `unresolved`) and paraphrase detections are
not part of this.

## Acceptance criteria

- [x] A kept and a replaced quote each add one to the day's count, in all 11 languages; a failing write
      neither delays nor breaks the answer, and the finalize recovery path does not count twice.
- [x] The email (text and HTML) shows the new section, also with nothing to count or without the table.
- [x] The log-only section's numbers do not change.
- [x] The workbook shows the metric and the example log lines.
- [ ] Owner step: after deploy, open the workbook and check that the new panel loads.
