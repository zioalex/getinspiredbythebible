---
id: BITB-533
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-28
prs: []
follow_ups: []
depends_on: []
---

# BITB-533: The Weekly Report Email Quotes Feedback Comments, Which the Privacy Policy Says Emails Never Do

Found in the review of BITB-532.

## Problem

`api/reports/weekly_report.py` puts the text of recent negative feedback comments in the weekly email
to the operator (`render_text` and `render_html`, "Recent negative comments"). The privacy policy says
in all 11 languages that notification emails contain no message text or content. The comment then also
leaves our 30-day deletion: it stays in the mailbox and with the email provider (SMTP2GO).

## Requirements

- The email carries counts, dates, reasons and message ids, not comment text. The comments stay
  readable through the feedback export (`docs/HOW-TO-EXPORT-FEEDBACK.md`).
- Or, if the owner prefers to keep the comments in the email, the policy says so in all 11 languages.

## Acceptance criteria

- [ ] Owner step: choose between removing the comments and changing the policy (recommended: remove).
- [ ] A test pins that neither rendering of the report contains comment text, or that the policy
      discloses it.
