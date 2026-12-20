---
id: BITB-456
status: todo
priority: P3
kind: feature
milestone: R3
size: M
created: 2026-12-20
prs: []
depends_on: [BITB-455]
---

# BITB-456: iPhone Read Aloud Speaks Verse References As Written

Follow-up of BITB-455. Android turns a reference such as `John 3:16` into spoken words before reading it
(`speakableChunks`). The iPhone reads the plain answer text, so a reference is read as written. iOS has no verse
parser (BITB-059), so the spoken form has to come from the server. The parity registry row `read-aloud` stays
`partial` until this lands.
