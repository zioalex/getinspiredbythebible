---
id: BITB-452
status: todo
priority: P3
kind: nfr
milestone: R3
size: S
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-439]
---

# BITB-452: Explain a disabled Send button on the contact and diagnostic forms

Follow-up of BITB-439. On Android and iPhone the Send button of the contact form and the bug report stays disabled until the form is valid, and field errors show only after a failed Send press (which a disabled button cannot receive), so a person may not see why they cannot send.

## Requirements

- Mark a field as touched when it loses focus and show its error then; keep Send enabled and show all errors on press, or add a one-line hint under a disabled button.
- Same behaviour on Android (`ContactFormBottomSheet`, `DiagnosticReportBottomSheet`) and iPhone; VoiceOver announces the error.
- Strings reuse the existing required/invalid texts (11 languages).

## Acceptance criteria

- [ ] A blank required field shows its error after leaving it, on both platforms.
- [ ] Tests for the touched logic on both platforms.
