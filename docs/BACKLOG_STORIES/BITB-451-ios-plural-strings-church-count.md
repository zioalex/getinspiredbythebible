---
id: BITB-451
status: todo
priority: P3
kind: feature
milestone: R3
size: S
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-439]
---

# BITB-451: Plural strings on iOS and the church result count

Follow-up of BITB-439. Android shows "Found N churches" (plural `church_finder_found_count`); the iPhone church finder has no count line because the iOS string pipeline has no plural support.

## Requirements

- `scripts/generate_ios_strings.py` reads Android `<plurals>` and writes `.xcstrings` plural variations for all 11 languages (CLDR categories: ru few/many, ar zero/two/few/many).
- `LocalizedBundle` formats a plural for the selected language, not the device one.
- Add the "Found N churches" line to the church finder using it; tests in all 11 languages for counts 0, 1, 2, 5, 21.

## Acceptance criteria

- [ ] Generator `--check` and tests cover plurals.
- [ ] Church finder shows the count; the registry note about the missing line is removed.
