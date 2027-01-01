---
id: BITB-549
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-29
prs: []
depends_on: [BITB-513]
---

# BITB-549: Trial Letting The Model Emit A Verse Marker

Follow-up of BITB-513. Trial letting the model write a marker such as `[[V3]]` that the server fills with the verse
text from the database. The owner moved this out of R2 (2026-12-29).

## Acceptance criteria

- [ ] Owner step: decide whether to run the marker trial (needs an OpenRouter key, about 300 calls).
